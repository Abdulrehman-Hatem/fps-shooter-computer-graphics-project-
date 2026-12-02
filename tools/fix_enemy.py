with open(r"src\game\enemy.py", "r") as f:
    content = f.read()

old = """        ) -> None:
        \"\"\"Update LOS and fire a projectile after a completed telegraph.\"\"\"
        self._tick_flash(delta_time)
        if self.health <= 0.0:
            return
        # Reposition between shots, but never while a telegraph is active.
        if self._telegraph_timer <= 0.0 and enemies:"""

new = """        ) -> None:
        \"\"\"Update LOS and fire a projectile after a completed telegraph.\"\"\"
        self._tick_flash(delta_time)
        if self.health <= 0.0:
            return
        prop_boxes = prop_collision_boxes or []
        # Reposition between shots, but never while a telegraph is active.
        if self._telegraph_timer <= 0.0 and enemies:"""

if old in content:
    content = content.replace(old, new)
    with open(r"src\game\enemy.py", "w") as f:
        f.write(content)
    print("Done 1")
else:
    print("Not found 1")

# Also replace prop_collision_boxes with prop_boxes in the collision calls
content = content.replace(
    "SimpleNamespace(boxes=world_boxes, prop_collision_boxes=prop_collision_boxes)",
    "SimpleNamespace(boxes=world_boxes, prop_collision_boxes=prop_boxes)"
)

# Replace the _keep_distance call
old2 = """            self._keep_distance(
                horizontal_direction,
                horizontal_distance,
                world_boxes,
                prop_collision_boxes,
                delta_time,
            )"""

new2 = """            self._keep_distance(
                horizontal_direction,
                horizontal_distance,
                world_boxes,
                prop_boxes,
                delta_time,
            )"""

if old2 in content:
    content = content.replace(old2, new2)
    with open(r"src\game\enemy.py", "w") as f:
        f.write(content)
    print("Done 2")
else:
    print("Not found 2")

with open(r"src\game\enemy.py", "w") as f:
    f.write(content)
print("All done")