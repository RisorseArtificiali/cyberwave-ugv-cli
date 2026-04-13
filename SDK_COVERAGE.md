# SDK Coverage — ugv_ctl.py vs Cyberwave Python SDK

Tracking which SDK features are implemented in the CLI.
Compatible with Cyberwave Python SDK **v0.4.1+**.

## Implemented

| SDK Method | CLI Command | Notes |
|---|---|---|
| `robot.joints.list()` | `joints` | Shows position, velocity, effort |
| `robot.joints.get(name)` | `joint-get NAME` | |
| `robot.joints.get_all()` | `joints` | Via REST parallel arrays |
| `robot.joints.set(name, val)` | `joint-set NAME VAL` | Degrees by default, `--radians` |
| `robot.move_forward(distance)` | `forward DIST` | |
| `robot.move_backward(distance)` | `backward DIST` | |
| `robot.turn_left(angle)` | `turn-left ANGLE` | Degrees |
| `robot.turn_right(angle)` | `turn-right ANGLE` | Degrees |
| `robot.joints.set(joint, ...)` | `pan ANGLE` | Configurable joint name via `--joint` |
| `robot.joints.set(joint, ...)` | `tilt ANGLE` | Configurable joint name via `--joint` |
| `robot.capture_frame(format)` | `capture` | JPEG or burst |
| `robot.capture_frames(count, interval)` | `capture --burst N` | |
| `robot.edge_photo(format, timeout)` | `capture --edge` | Direct MQTT capture from edge device |
| `robot.camera.read(format)` | `camera-read` | NumPy or raw bytes |
| `robot.camera.snapshot(path)` | `camera-snapshot` | JPEG to file |
| `robot.has_sensor(type)` | `sensors` | RGB/depth/lidar check |
| `robot.capabilities` | `sensors` | Full capability dump |
| `robot.edit_position(x, y, z)` | `position X Y Z` | |
| `robot.edit_rotation(yaw)` | `rotation YAW` | Degrees |
| `cw.workflows.list()` | `workflows` | |
| `cw.workflows.trigger(uuid)` | `workflow-trigger UUID` | `--wait` support |
| Twin info + joint states | `info` | |

## Not yet implemented

| SDK Method | Priority | Notes |
|---|---|---|
| `robot.move([x,y,z])` | Medium | Move to absolute position |
| `robot.rotate(yaw=, pitch=, roll=, quaternion=)` | Medium | Full rotation (CLI only does yaw via `edit_rotation`) |
| `robot.edit_scale(x, y, z)` | Low | Scale twin in environment |
| `robot.edit_rotation(pitch=, roll=, quaternion=)` | Low | CLI only does yaw |
| `robot.navigation.goto([x,y,z])` | High | Navigate to waypoint |
| `robot.navigation.follow_path(waypoints)` | High | Multi-waypoint path |
| `robot.navigation.stop()` | High | Stop navigation |
| `robot.navigation.pause()` | Medium | Pause navigation |
| `robot.navigation.resume()` | Medium | Resume navigation |
| `robot.navigation.plan()` | Medium | Build a NavigationPlan |
| `robot.motion.pose(name=, joints=)` | High | Go to named keyframe pose |
| `robot.motion.animation(name)` | Medium | Play animation |
| `robot.motion.list_keyframes()` | Medium | List available poses |
| `robot.motion.list_animations()` | Medium | List available animations |
| `robot.alerts.create(name, severity=)` | Medium | Create an alert |
| `robot.alerts.list(status=)` | Medium | List alerts |
| `robot.alerts.get(uuid)` | Low | Get single alert |
| `robot.subscribe_joints(callback)` | High | Real-time MQTT joint stream |
| `robot.subscribe_position(callback)` | Medium | Real-time position updates |
| `robot.subscribe_rotation(callback)` | Medium | Real-time rotation updates |
| `robot.subscribe(callback)` | Medium | General twin updates |
| `robot.controller.keyboard(bindings)` | High | Interactive keyboard teleop |
| `robot.camera.stream(fps)` | Low | On-device only (edge) |
| `robot.start_streaming()` | Low | On-device only (edge) |
| `robot.stop_streaming()` | Low | On-device only (edge) |
| `robot.edge_photos(count, ...)` | Medium | Multiple edge captures |
| `robot.get_controllable_joint_names()` | Low | List controllable joints |
| `robot.get_calibration()` | Low | Read joint calibration |
| `robot.update_calibration(...)` | Low | Write joint calibration |
| `robot.delete_calibration()` | Low | Remove calibration |
| `robot.get_schema()` | Low | Read twin schema |
| `robot.update_schema(path, value)` | Low | Patch twin schema |
| `robot.refresh()` | Low | Re-fetch twin data |
| `robot.delete()` | Low | Delete the twin |
| `robot.add_to_environment(uuid)` | Low | Move twin to another env |
