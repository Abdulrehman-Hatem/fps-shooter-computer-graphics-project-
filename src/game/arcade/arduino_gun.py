"""Non-blocking USB serial controller for the 6Shooter Arduino Nano light gun.

Streams 57600-baud lines from the Nano:
    GUN <gx> <gy> <gz> <jx> <jy> <fire> <duck> <pause>

- Auto-detects the Arduino/CH340/FTDI COM port (zero config needed).
- Runs in a background daemon thread so OpenGL never blocks.
- Drains the entire OS serial RX buffer in each burst and publishes only the
  newest packet (eliminating joystick/gyro queue lag) while latching any
  trigger press seen inside skipped packets so fast shots are never dropped.
- Gracefully stays inactive if pyserial is not installed or no gun is plugged in.
"""

from __future__ import annotations

from dataclasses import dataclass
import threading
import time


# Easy orientation tuning (flip True/False once mounted inside your gun shell)
AIM_AXIS_X = "gz"       # Left/right gyro axis ("gx", "gy", or "gz")
AIM_AXIS_Y = "gy"       # Up/down gyro axis ("gx", "gy", or "gz")
INVERT_AIM_X = True     # Standard MPU6050 flat mount: +gz is counter-clockwise (left)
INVERT_AIM_Y = False    # Standard MPU6050 flat mount: +gy is down
INVERT_JOY_X = False
INVERT_JOY_Y = True     # Standard KY-023: pushing stick forward decreases raw analog value
AIM_SENSITIVITY_X = 0.0085  # Screen-width fraction per degree of rotation
AIM_SENSITIVITY_Y = 0.0110  # Screen-height fraction per degree of rotation


@dataclass
class GunPollResult:
    """Per-frame hardware controller state consumed by Arcade Mode."""

    connected: bool = False
    port_name: str = ""
    delta_aim_x: float = 0.0
    delta_aim_y: float = 0.0
    joy_x: float = 0.0
    joy_y: float = 0.0
    fire_held: bool = False
    fire_just_pressed: bool = False
    duck_held: bool = False
    pause_held: bool = False
    pause_just_pressed: bool = False
    pause_just_released: bool = False
    recenter_just_pressed: bool = False


def parse_nano_gun_line(line: str) -> tuple[float, float, float, float, float, bool, bool, bool] | None:
    """Parse 'GUN <gx> <gy> <gz> <jx> <jy> <fire> <duck> <pause>'."""
    parts = line.strip().split()
    if len(parts) != 9 or parts[0] != "GUN":
        return None
    try:
        gx = float(parts[1])
        gy = float(parts[2])
        gz = float(parts[3])
        jx = max(-1.0, min(1.0, float(parts[4])))
        jy = max(-1.0, min(1.0, float(parts[5])))
        fire = int(parts[6]) != 0
        duck = int(parts[7]) != 0
        pause = int(parts[8]) != 0
        return (gx, gy, gz, jx, jy, fire, duck, pause)
    except (ValueError, IndexError):
        return None


class ArduinoGunController:
    """Background serial reader that turns Nano gyro/joystick/buttons into game input."""

    def __init__(self, baudrate: int = 57600, port: str | None = None) -> None:
        self.baudrate = baudrate
        self.preferred_port = port
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

        self._connected = False
        self._port_name = ""
        self._gx = 0.0
        self._gy = 0.0
        self._gz = 0.0
        self._jx = 0.0
        self._jy = 0.0
        self._fire = False
        self._fire_latched = False
        self._duck = False
        self._pause = False

        # Edge-detection state on main thread
        self._prev_fire = False
        self._prev_duck = False
        self._prev_pause = False

        self._start_thread()

    def _start_thread(self) -> None:
        try:
            import serial  # noqa: F401
            import serial.tools.list_ports  # noqa: F401
        except ImportError:
            return
        self._thread = threading.Thread(target=self._reader_loop, daemon=True)
        self._thread.start()

    def _find_port(self) -> str | None:
        if self.preferred_port:
            return self.preferred_port
        try:
            import serial.tools.list_ports as list_ports
        except ImportError:
            return None
        ports = list(list_ports.comports())
        # Prioritize USB-Serial / CH340 / Arduino / FTDI adapters
        for p in ports:
            desc = f"{p.description} {p.manufacturer or ''} {p.hwid or ''}".lower()
            if any(k in desc for k in ("ch340", "arduino", "usb-serial", "ftdi", "cp210", "usb serial")):
                return p.device
        return ports[0].device if ports else None

    def _consume_chunk(self, buf: bytearray, chunk: bytes) -> bytearray:
        """Parse all complete lines in *chunk*, keeping only the latest state.

        Returns the leftover partial-line buffer. Latches any ``fire == True``
        seen in intermediate packets so fast trigger pulls are never missed even
        when multiple queued packets are drained in one burst.
        """
        buf.extend(chunk)
        # Guard against unbounded growth if garbage arrives without newlines
        if len(buf) > 4096:
            del buf[:-512]
        if b"\n" not in buf:
            return buf

        lines = buf.split(b"\n")
        remainder = bytearray(lines.pop())  # Incomplete trailing line

        latest = None
        saw_fire = False
        for raw in lines:
            if not raw:
                continue
            try:
                text = raw.decode("ascii", errors="ignore")
            except Exception:
                continue
            parsed = parse_nano_gun_line(text)
            if parsed is not None:
                latest = parsed
                if parsed[5]:
                    saw_fire = True

        if latest is not None:
            gx, gy, gz, jx, jy, fire, duck, pause = latest
            with self._lock:
                self._gx = gx
                self._gy = gy
                self._gz = gz
                self._jx = jx
                self._jy = jy
                self._fire = fire
                if saw_fire:
                    self._fire_latched = True
                self._duck = duck
                self._pause = pause

        return remainder

    def _reader_loop(self) -> None:
        import serial

        while not self._stop_event.is_set():
            port = self._find_port()
            if not port:
                time.sleep(1.5)
                continue
            ser = None
            try:
                ser = serial.Serial(port, self.baudrate, timeout=0.05)
                try:
                    ser.reset_input_buffer()
                except Exception:
                    pass
                with self._lock:
                    self._connected = True
                    self._port_name = port
                rx_buf = bytearray()
                while not self._stop_event.is_set():
                    waiting = getattr(ser, "in_waiting", 0)
                    chunk = ser.read(waiting if waiting > 0 else 1)
                    if not chunk:
                        continue
                    rx_buf = self._consume_chunk(rx_buf, chunk)
            except Exception:
                with self._lock:
                    self._connected = False
                    self._port_name = ""
                    self._gx = self._gy = self._gz = 0.0
                    self._jx = self._jy = 0.0
                    self._fire = self._fire_latched = False
                    self._duck = self._pause = False
                time.sleep(1.5)
            finally:
                if ser is not None:
                    try:
                        ser.close()
                    except Exception:
                        pass

    def poll(self, dt: float) -> GunPollResult:
        """Read latest gun state and integrate gyro velocity over dt."""
        with self._lock:
            connected = self._connected
            port_name = self._port_name
            axes = {"gx": self._gx, "gy": self._gy, "gz": self._gz}
            jx = self._jx
            jy = self._jy
            fire = self._fire
            fire_latched = self._fire_latched
            self._fire_latched = False
            duck = self._duck
            pause = self._pause

        if not connected:
            self._prev_fire = False
            self._prev_duck = False
            self._prev_pause = False
            return GunPollResult(connected=False)

        raw_ax = axes.get(AIM_AXIS_X, 0.0)
        raw_ay = axes.get(AIM_AXIS_Y, 0.0)
        if INVERT_AIM_X:
            raw_ax = -raw_ax
        if INVERT_AIM_Y:
            raw_ay = -raw_ay
        if INVERT_JOY_X:
            jx = -jx
        if INVERT_JOY_Y:
            jy = -jy

        # Duck button (D8) ducks behind cover AND snaps crosshair back to center on press.
        # Pause switch (D7) is latching: pushed IN (True) = paused, pushed OUT (False) = unpaused.
        effective_fire = fire or fire_latched
        fire_just = effective_fire and not self._prev_fire
        recenter_just = duck and not self._prev_duck
        pause_just = pause and not self._prev_pause
        pause_released = (not pause) and self._prev_pause

        self._prev_fire = fire
        self._prev_duck = duck
        self._prev_pause = pause

        return GunPollResult(
            connected=True,
            port_name=port_name,
            delta_aim_x=raw_ax * dt * AIM_SENSITIVITY_X,
            delta_aim_y=raw_ay * dt * AIM_SENSITIVITY_Y,
            joy_x=jx,
            joy_y=jy,
            fire_held=effective_fire,
            fire_just_pressed=fire_just,
            duck_held=duck,
            pause_held=pause,
            pause_just_pressed=pause_just,
            pause_just_released=pause_released,
            recenter_just_pressed=recenter_just,
        )

    def close(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=0.5)
