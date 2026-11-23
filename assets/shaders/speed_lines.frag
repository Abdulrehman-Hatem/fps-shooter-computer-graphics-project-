#version 330 core

out vec4 FragColor;

uniform float uOpacity;
uniform float uTime;
uniform vec2 uResolution;
uniform int u_movement_state;

float hash1(float value)
{
    value = fract(value * 0.1031);
    value *= value + 33.33;
    value *= value + value;
    return fract(value);
}

void main()
{
    vec2 uv = (gl_FragCoord.xy * 2.0 - uResolution) / uResolution.y;

    vec2 center = vec2(0.0);
    if (u_movement_state == 2)
    {
        center.y = 0.18;
    }

    vec2 polarPosition = uv - center;
    float radius = length(polarPosition);
    float angle = atan(polarPosition.y, polarPosition.x);

    float angleSector = angle * (
        u_movement_state == 2 ? 16.0 :
        u_movement_state == 1 ? 18.0 : 34.0
    );
    float sectorFloor = floor(angleSector);
    float sectorHash = hash1(sectorFloor);
    float sectorPhase = hash1(sectorFloor + 17.0);

    float clearRadius = u_movement_state == 2 ? 0.78 :
                        u_movement_state == 1 ? 0.52 : 0.30;
    float radialFade = smoothstep(clearRadius - 0.12, clearRadius + 0.12, radius);
    radialFade *= 1.0 - smoothstep(1.20, 2.20, radius);
    float centerMask = 1.0 - smoothstep(clearRadius - 0.16, clearRadius, radius);
    radialFade *= 1.0 - centerMask;

    float streakSeed = sectorHash;
    float streakMotion = fract(sectorPhase + uTime * (u_movement_state == 1 ? 2.8 : 1.2));
    float streakDistance = fract(radius * (u_movement_state == 2 ? 0.75 : 1.4) - streakMotion);
    float streakEnvelope = sin(streakDistance * 3.14159265);
    float streak = pow(max(streakEnvelope, 0.0), u_movement_state == 2 ? 4.0 : 2.0);

    float angularEdge = abs(fract(angleSector) - 0.5);
    float sharpLine = 1.0 - smoothstep(
        u_movement_state == 2 ? 0.025 : 0.04 + streakSeed * 0.08,
        u_movement_state == 2 ? 0.055 : 0.11,
        angularEdge
    );
    float lineGate = step(
        u_movement_state == 2 ? 0.72 :
        u_movement_state == 1 ? 0.66 : 0.38,
        sectorHash
    );
    float streaks = max(streak * sharpLine * lineGate, sharpLine * lineGate * 0.22);

    vec3 lineColor = vec3(0.82, 0.92, 1.0);
    if (u_movement_state == 1)
    {
        lineColor = vec3(1.0, 1.0, 1.0);
    }
    else if (u_movement_state == 2)
    {
        lineColor = vec3(0.92, 0.95, 1.0);
    }

    float alpha = streaks * radialFade * uOpacity;
    FragColor = vec4(lineColor, alpha);
}
