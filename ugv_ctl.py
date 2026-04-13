#!/usr/bin/env python3
"""UGV CLI — remote control your robot via the Cyberwave Python SDK.

Usage:
    ugv_ctl.py [global-options] COMMAND [command-options]

Environment variables:
    CYBERWAVE_TWIN_ID          Twin UUID (required unless --twin-id is passed)
    CYBERWAVE_ENVIRONMENT_ID   Environment UUID (required unless --environment-id or --force-no-environment-id)
    CYBERWAVE_API_KEY          API token (required unless --token is passed)

Joint names are robot-specific (defined in the robot's URDF/manifest).
Run `ugv_ctl.py joints` to discover your robot's joint names.
"""

import argparse
import json
import logging
import os
import sys
import textwrap


def _load_dotenv():
    """Load .env file from the current directory if it exists."""
    env_path = os.path.join(os.getcwd(), ".env")
    if not os.path.isfile(env_path):
        return
    with open(env_path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip("\"'")
            if key not in os.environ:
                os.environ[key] = value


def _get_client(args):
    """Create and return (cw, robot) from global args."""
    from cyberwave import Cyberwave

    _load_dotenv()

    token = args.token or os.environ.get("CYBERWAVE_API_KEY") or os.environ.get("CYBERWAVE_API_TOKEN")
    if not token:
        print("Error: no API token. Set CYBERWAVE_API_KEY or pass --token.", file=sys.stderr)
        sys.exit(1)

    twin_id = args.twin_id or os.environ.get("CYBERWAVE_TWIN_ID")
    if not twin_id:
        print("Error: no twin ID. Set CYBERWAVE_TWIN_ID or pass --twin-id.", file=sys.stderr)
        sys.exit(1)

    env_id = args.environment_id or os.environ.get("CYBERWAVE_ENVIRONMENT_ID")
    if not env_id and not args.force_no_environment_id:
        print("Error: no environment ID. Set CYBERWAVE_ENVIRONMENT_ID or pass --environment-id.", file=sys.stderr)
        print("       Use --force-no-environment-id to skip (may create duplicate environments).", file=sys.stderr)
        sys.exit(1)

    os.environ["CYBERWAVE_API_KEY"] = token
    if env_id:
        os.environ["CYBERWAVE_ENVIRONMENT_ID"] = env_id
    cw = Cyberwave(mode=args.mode)
    robot = cw.twin(twin_id=twin_id, environment_id=env_id)
    return cw, robot


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def cmd_joints(args):
    """Show all joint states."""
    cw, robot = _get_client(args)
    states = cw.twins.get_joint_states(args.twin_id or os.environ["CYBERWAVE_TWIN_ID"])
    joints = dict(zip(states.name, states.position))
    velocities = dict(zip(states.name, states.velocity))
    efforts = dict(zip(states.name, states.effort))

    if args.json:
        print(json.dumps({"joints": {
            name: {"position": joints[name], "velocity": velocities[name], "effort": efforts[name]}
            for name in joints
        }}, indent=2))
    else:
        print(f"{'Joint':<35} {'Position':>10} {'Velocity':>10} {'Effort':>10}")
        print("-" * 70)
        for name in joints:
            print(f"{name:<35} {joints[name]:>10.4f} {velocities[name]:>10.4f} {efforts[name]:>10.4f}")
    cw.disconnect()


def cmd_joint_get(args):
    """Get a single joint value."""
    cw, robot = _get_client(args)
    states = cw.twins.get_joint_states(args.twin_id or os.environ["CYBERWAVE_TWIN_ID"])
    joints = dict(zip(states.name, states.position))

    if args.name not in joints:
        print(f"Error: joint '{args.name}' not found. Available: {', '.join(joints.keys())}", file=sys.stderr)
        cw.disconnect()
        sys.exit(1)

    if args.json:
        print(json.dumps({"joint": args.name, "position": joints[args.name]}))
    else:
        print(f"{args.name}: {joints[args.name]:.4f}")
    cw.disconnect()


def cmd_joint_set(args):
    """Set a joint to a given value."""
    cw, robot = _get_client(args)
    use_degrees = not args.radians
    robot.joints.set(args.name, args.value, degrees=use_degrees)
    unit = "deg" if use_degrees else "rad"
    print(f"Set {args.name} = {args.value} {unit}")
    cw.disconnect()


def _send_stop(robot):
    """Send zero velocity via every available channel and wait for delivery."""
    import time as _time
    robot._connect_to_mqtt_if_not_connected()
    topic = f"cyberwave/twin/{robot.uuid}/command"
    ts = _time.time()
    # Send zero velocity for both source types (covers simulation + live)
    for src in ("sim_tele", "tele"):
        robot.client.mqtt.publish(topic, {
            "source_type": src,
            "command": "move_forward",
            "data": {"linear_x": 0.0, "angular_z": 0.0},
            "timestamp": ts,
        })
        robot.client.mqtt.publish(topic, {
            "source_type": src,
            "command": "stop",
            "data": {"linear_x": 0.0, "angular_z": 0.0},
            "timestamp": ts,
        })
    # Give MQTT time to deliver (QoS 0 = fire-and-forget)
    _time.sleep(0.5)
    # Also try navigation stop via REST
    try:
        robot.navigation.stop()
    except Exception:
        pass


def _timed_move(robot, cw, start_fn, speed, distance_or_angle, label):
    """Start movement, wait for distance/angle, then stop."""
    import time as _time
    duration = abs(distance_or_angle / speed)
    start_fn(speed)
    print(f"{label}: velocity={speed}, duration={duration:.1f}s")
    try:
        _time.sleep(duration)
    except KeyboardInterrupt:
        print("\nInterrupted!")
    _send_stop(robot)
    print("Stopped.")
    cw.disconnect()


def cmd_forward(args):
    """Move the robot forward."""
    cw, robot = _get_client(args)
    _timed_move(robot, cw,
                lambda s: robot.move_forward(distance=s),
                args.speed, args.metres, f"Forward {args.metres}m")


def cmd_backward(args):
    """Move the robot backward."""
    cw, robot = _get_client(args)
    _timed_move(robot, cw,
                lambda s: robot.move_forward(distance=-s),
                args.speed, args.metres, f"Backward {args.metres}m")


def cmd_turn_left(args):
    """Turn the robot left."""
    import math
    cw, robot = _get_client(args)
    angle_rad = math.radians(args.degrees)
    _timed_move(robot, cw,
                lambda s: robot.turn_left(angle=s),
                args.speed, angle_rad, f"Turn left {args.degrees} deg")


def cmd_turn_right(args):
    """Turn the robot right."""
    import math
    cw, robot = _get_client(args)
    angle_rad = math.radians(args.degrees)
    _timed_move(robot, cw,
                lambda s: robot.turn_right(angle=s),
                args.speed, angle_rad, f"Turn right {args.degrees} deg")


def cmd_stop(args):
    """Emergency stop — zero velocity + navigation stop."""
    cw, robot = _get_client(args)
    _send_stop(robot)
    print("STOP sent (zero velocity + navigation halt)")
    cw.disconnect()


def cmd_pan(args):
    """Set the pan (horizontal) camera angle."""
    cw, robot = _get_client(args)
    use_degrees = not args.radians
    robot.joints.set(args.joint, args.angle, degrees=use_degrees)
    unit = "deg" if use_degrees else "rad"
    print(f"Pan set to {args.angle} {unit}")
    cw.disconnect()


def cmd_tilt(args):
    """Set the tilt (vertical) camera angle."""
    cw, robot = _get_client(args)
    use_degrees = not args.radians
    robot.joints.set(args.joint, args.angle, degrees=use_degrees)
    unit = "deg" if use_degrees else "rad"
    print(f"Tilt set to {args.angle} {unit}")
    cw.disconnect()


def cmd_capture(args):
    """Capture a camera frame."""
    cw, robot = _get_client(args)

    if args.edge:
        # Use edge_photo() — direct MQTT capture from edge device
        fmt = args.format if args.format in ("numpy", "bytes", "pil", "path") else "path"
        frame = robot.edge_photo(format=fmt, timeout=args.timeout)
        if fmt == "path":
            output = args.output or "ugv_capture.jpg"
            import shutil
            if frame != output:
                shutil.move(frame, output)
            print(f"Saved edge photo to: {output}")
        elif fmt == "numpy":
            print(f"Edge photo: shape={frame.shape}, dtype={frame.dtype}")
            if args.output:
                import numpy as np
                np.save(args.output, frame)
                print(f"Saved NumPy array to: {args.output}")
        elif fmt == "bytes":
            print(f"Edge photo: {len(frame)} bytes")
            if args.output:
                with open(args.output, "wb") as f:
                    f.write(frame)
                print(f"Saved raw bytes to: {args.output}")
        elif fmt == "pil":
            output = args.output or "ugv_capture.jpg"
            frame.save(output)
            print(f"Saved PIL image to: {output}")
    elif args.burst and args.burst > 1:
        frames = robot.capture_frames(count=args.burst, interval_ms=args.interval, mock=args.mock)
        print(f"Captured {len(frames)} frames")
        for i, f in enumerate(frames):
            print(f"  Frame {i}: shape={f.shape}")
    else:
        output = args.output or "ugv_capture.jpg"
        import shutil
        path = robot.capture_frame("path", mock=args.mock)
        if path != output:
            shutil.move(path, output)
        print(f"Saved frame to: {output}")
    cw.disconnect()


def cmd_camera_read(args):
    """Read a frame from the camera as raw bytes or NumPy array."""
    cw, robot = _get_client(args)
    fmt = args.format
    sensor_id = args.sensor_id
    frame = robot.camera.read(format=fmt, sensor_id=sensor_id, mock=args.mock)
    if fmt == "numpy":
        print(f"Frame: shape={frame.shape}, dtype={frame.dtype}")
        if args.output:
            import numpy as np
            np.save(args.output, frame)
            print(f"Saved NumPy array to: {args.output}")
    else:
        print(f"Frame: {len(frame)} bytes")
        if args.output:
            with open(args.output, "wb") as f:
                f.write(frame)
            print(f"Saved raw bytes to: {args.output}")
    cw.disconnect()


def cmd_camera_snapshot(args):
    """Save a camera snapshot to a file."""
    cw, robot = _get_client(args)
    output = args.output or "ugv_snapshot.jpg"
    sensor_id = args.sensor_id
    path = robot.camera.snapshot(path=output, sensor_id=sensor_id, mock=args.mock)
    print(f"Snapshot saved to: {path}")
    cw.disconnect()


def cmd_sensors(args):
    """Show sensor info and capabilities."""
    cw, robot = _get_client(args)
    caps = robot.capabilities

    if args.json:
        print(json.dumps({
            "sensors": caps.get("sensors", []),
            "has_rgb": robot.has_sensor("rgb"),
            "has_depth": robot.has_sensor("depth"),
            "has_lidar": robot.has_sensor("lidar"),
            "locomotion_mode": caps.get("locomotion_mode"),
            "has_wheels": caps.get("has_wheels"),
            "has_legs": caps.get("has_legs"),
            "can_fly": caps.get("can_fly"),
            "can_grip": caps.get("can_grip"),
            "power_source": caps.get("power_source"),
        }, indent=2))
    else:
        print("Sensors:")
        sensors = caps.get("sensors", [])
        if not sensors:
            print("  (none)")
        for s in sensors:
            params = s.get("parameters", {})
            res = ""
            if params.get("width") and params.get("height"):
                res = f" {params['width']}x{params['height']}"
            fps = ""
            if params.get("update_rate"):
                fps = f" @{params['update_rate']}fps"
            fov = ""
            if params.get("fov_horizontal") and params.get("fov_vertical"):
                fov = f" FOV {params['fov_horizontal']}x{params['fov_vertical']}"
            print(f"  [{s.get('type', '?')}] {s.get('name', '?')}{res}{fps}{fov}")
            if s.get("model"):
                print(f"         model: {s['model']}")

        print()
        print("Sensor checks:")
        for sensor_type in ["rgb", "depth", "lidar"]:
            status = "yes" if robot.has_sensor(sensor_type) else "no"
            print(f"  {sensor_type}: {status}")

        print()
        print("Capabilities:")
        print(f"  locomotion:   {caps.get('locomotion_mode', 'none')}")
        print(f"  wheels:       {'yes' if caps.get('has_wheels') else 'no'}")
        print(f"  legs:         {'yes' if caps.get('has_legs') else 'no'}")
        print(f"  fly:          {'yes' if caps.get('can_fly') else 'no'}")
        print(f"  grip:         {'yes' if caps.get('can_grip') else 'no'}")
        print(f"  power:        {caps.get('power_source', 'unknown')}")
    cw.disconnect()


def cmd_position(args):
    """Set the twin's position in the environment."""
    cw, robot = _get_client(args)
    robot.edit_position(x=args.x, y=args.y, z=args.z)
    print(f"Position set to ({args.x}, {args.y}, {args.z})")
    cw.disconnect()


def cmd_rotation(args):
    """Set the twin's rotation (yaw) in the environment."""
    cw, robot = _get_client(args)
    robot.edit_rotation(yaw=args.yaw)
    print(f"Rotation set to yaw={args.yaw} deg")
    cw.disconnect()


def cmd_info(args):
    """Show twin info and current joint states."""
    cw, robot = _get_client(args)
    twin_id = args.twin_id or os.environ["CYBERWAVE_TWIN_ID"]

    print(f"Twin:        {robot}")
    print(f"Twin UUID:   {twin_id}")
    print(f"Mode:        {args.mode}")
    print()

    states = cw.twins.get_joint_states(twin_id)
    joints = dict(zip(states.name, states.position))
    print("Joints:")
    for name, pos in joints.items():
        print(f"  {name}: {pos:.4f}")
    cw.disconnect()


def cmd_workflows(args):
    """List available workflows."""
    cw, _robot = _get_client(args)
    workflows = cw.workflows.list()
    if not workflows:
        print("No workflows found.")
    else:
        print(f"Found {len(workflows)} workflow(s):")
        for wf in workflows:
            print(f"  - {wf.name}: {wf.uuid}")
    cw.disconnect()


def cmd_workflow_trigger(args):
    """Trigger a workflow by UUID."""
    cw, _robot = _get_client(args)
    inputs = {}
    if args.inputs:
        inputs = json.loads(args.inputs)
    run = cw.workflows.trigger(args.uuid, inputs=inputs)
    print(f"Triggered workflow {args.uuid}")
    if args.wait:
        run.wait(timeout=args.timeout)
        print(f"Workflow run status: {run.status}")
    cw.disconnect()


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

COMPLETION_BASH = r'''
# Bash completion for ugv_ctl
# Source this file or add to ~/.bashrc:
#   eval "$(python ugv_ctl.py --completion bash)"

_ugv_ctl_complete() {
    local cur prev commands global_opts
    COMPREPLY=()
    cur="${COMP_WORDS[COMP_CWORD]}"
    prev="${COMP_WORDS[COMP_CWORD-1]}"

    commands="joints joint-get joint-set forward backward turn-left turn-right stop pan tilt capture camera-read camera-snapshot sensors position rotation info workflows workflow-trigger"
    global_opts="--twin-id --environment-id --force-no-environment-id --token --mode --json --help --completion"

    # Find which subcommand (if any) has been typed
    local subcmd=""
    for ((i=1; i < COMP_CWORD; i++)); do
        case "${COMP_WORDS[i]}" in
            joints|joint-get|joint-set|forward|backward|turn-left|turn-right|stop|pan|tilt|capture|camera-read|camera-snapshot|sensors|position|rotation|info|workflows|workflow-trigger)
                subcmd="${COMP_WORDS[i]}"
                break
                ;;
        esac
    done

    # Complete --mode values
    if [[ "$prev" == "--mode" ]]; then
        COMPREPLY=( $(compgen -W "simulation live" -- "$cur") )
        return 0
    fi

    # No subcommand yet — complete global opts + commands
    if [[ -z "$subcmd" ]]; then
        if [[ "$cur" == -* ]]; then
            COMPREPLY=( $(compgen -W "$global_opts" -- "$cur") )
        else
            COMPREPLY=( $(compgen -W "$commands" -- "$cur") )
        fi
        return 0
    fi

    # Subcommand-specific completions
    case "$subcmd" in
        joint-get|joint-set|pan|tilt)
            # Joint names are robot-specific — no hardcoded list
            # Users should run `ugv_ctl.py joints` to discover available names
            if [[ "$cur" == -* ]]; then
                COMPREPLY=( $(compgen -W "--radians --help" -- "$cur") )
            fi
            ;;
        capture)
            if [[ "$cur" == -* ]]; then
                COMPREPLY=( $(compgen -W "--output -o --burst --interval --edge --timeout --format --mock --help" -- "$cur") )
            elif [[ "$prev" == "--output" || "$prev" == "-o" ]]; then
                COMPREPLY=( $(compgen -f -- "$cur") )
            elif [[ "$prev" == "--format" ]]; then
                COMPREPLY=( $(compgen -W "numpy bytes pil path" -- "$cur") )
            fi
            ;;
        camera-read)
            if [[ "$cur" == -* ]]; then
                COMPREPLY=( $(compgen -W "--format -f --output -o --sensor-id --mock --help" -- "$cur") )
            elif [[ "$prev" == "--format" || "$prev" == "-f" ]]; then
                COMPREPLY=( $(compgen -W "numpy bytes" -- "$cur") )
            elif [[ "$prev" == "--output" || "$prev" == "-o" ]]; then
                COMPREPLY=( $(compgen -f -- "$cur") )
            fi
            ;;
        camera-snapshot)
            if [[ "$cur" == -* ]]; then
                COMPREPLY=( $(compgen -W "--output -o --sensor-id --mock --help" -- "$cur") )
            elif [[ "$prev" == "--output" || "$prev" == "-o" ]]; then
                COMPREPLY=( $(compgen -f -- "$cur") )
            fi
            ;;
        workflow-trigger)
            if [[ "$cur" == -* ]]; then
                COMPREPLY=( $(compgen -W "--inputs --wait --timeout --help" -- "$cur") )
            fi
            ;;
        joints|sensors|info|workflows)
            if [[ "$cur" == -* ]]; then
                COMPREPLY=( $(compgen -W "--help" -- "$cur") )
            fi
            ;;
        *)
            if [[ "$cur" == -* ]]; then
                COMPREPLY=( $(compgen -W "--help" -- "$cur") )
            fi
            ;;
    esac
    return 0
}

complete -F _ugv_ctl_complete ugv_ctl.py
complete -F _ugv_ctl_complete ugv_ctl
complete -F _ugv_ctl_complete ./ugv_ctl.py
'''


def build_parser():
    parser = argparse.ArgumentParser(
        prog="ugv_ctl",
        description="Robot CLI — remote control via Cyberwave SDK",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""\
            command reference:
              joints                              Read all joint states (position, velocity, effort)
              joint-get NAME                      Read a single joint value
              joint-set NAME VALUE [--radians]    Set a joint (degrees by default)
              forward METRES [-s SPEED]           Move forward by metres (default 0.3 m/s)
              backward METRES [-s SPEED]          Move backward by metres (default 0.3 m/s)
              turn-left DEGREES [-s SPEED]        Turn left by degrees (default 0.5 rad/s)
              turn-right DEGREES [-s SPEED]       Turn right by degrees (default 0.5 rad/s)
              stop                                Emergency stop — zero velocity + navigation halt
              pan ANGLE [--radians] [--joint NAME] Set camera pan/horizontal angle (degrees by default)
              tilt ANGLE [--radians] [--joint NAME] Set camera tilt/vertical angle (degrees by default)
              capture [-o FILE] [--burst N]       Capture a camera frame (JPEG) or burst of NumPy frames
              capture --edge [-o FILE]            Capture directly from edge device via MQTT
              camera-read [-f numpy|bytes] [-o F]  Read a frame as NumPy array or raw bytes
              camera-snapshot [-o FILE]           Save a JPEG snapshot from the camera
              sensors                             Show sensors, capabilities, and hardware info
              position X Y Z                      Set the twin's position in the environment (metres)
              rotation YAW                        Set the twin's yaw rotation in the environment (degrees)
              info                                Show twin connection info and all joint states
              workflows                           List available workflows
              workflow-trigger UUID [--wait]      Trigger a workflow by UUID

            Joint names are robot-specific (defined in the robot's URDF/manifest).
            Run `ugv_ctl.py joints` to discover your robot's joint names.

            Common UGV Beast joints:
              left_up_wheel_link_joint            Left front wheel
              left_down_wheel_link_joint          Left rear wheel
              right_up_wheel_link_joint           Right front wheel
              right_down_wheel_link_joint         Right rear wheel
              pt_base_link_to_pt_link1            Camera pan (horizontal)
              pt_link1_to_pt_link2                Camera tilt (vertical)

            environment variables:
              CYBERWAVE_TWIN_ID                   Twin UUID (or use --twin-id)
              CYBERWAVE_ENVIRONMENT_ID            Environment UUID (or use --environment-id)
              CYBERWAVE_API_KEY                   API token (or use --token)

            examples:
              ugv_ctl.py joints                                          # show all joints
              ugv_ctl.py joints --json                                   # same, JSON output
              ugv_ctl.py joint-get pt_base_link_to_pt_link1             # read pan angle
              ugv_ctl.py joint-set right_up_wheel_link_joint 45         # set wheel to 45 deg
              ugv_ctl.py joint-set right_up_wheel_link_joint 0.78 --radians
              ugv_ctl.py forward 1.0                                     # move 1 metre forward
              ugv_ctl.py forward 2.0 --speed 0.5                        # 2 metres, faster
              ugv_ctl.py backward 0.5                                   # move 0.5 metres backward
              ugv_ctl.py stop                                           # EMERGENCY STOP
              ugv_ctl.py turn-left 90                                   # turn left 90 degrees
              ugv_ctl.py turn-right 45 --speed 1.0                      # turn right 45 deg, faster
              ugv_ctl.py pan 30                                         # pan camera 30 deg
              ugv_ctl.py tilt -15                                       # tilt camera -15 deg
              ugv_ctl.py capture -o photo.jpg                           # save a camera frame
              ugv_ctl.py capture --edge -o photo.jpg                    # edge capture via MQTT
              ugv_ctl.py capture --burst 10 --interval 100              # burst: 10 frames, 100ms apart
              ugv_ctl.py position 1.0 0.0 0.5                          # move twin in env
              ugv_ctl.py rotation 90                                    # rotate twin 90 deg
              ugv_ctl.py --mode live forward 0.5                        # LIVE: command physical robot
              ugv_ctl.py info                                           # twin info + joints
              ugv_ctl.py workflows                                      # list workflows
              ugv_ctl.py workflow-trigger UUID --wait                   # trigger and wait

            bash completion:
              eval "$(ugv_ctl.py --completion bash)"
              # or add that line to your ~/.bashrc
        """),
    )

    # Global options
    parser.add_argument("--twin-id", help="Twin UUID (overrides CYBERWAVE_TWIN_ID)")
    parser.add_argument("--environment-id", help="Environment UUID (overrides CYBERWAVE_ENVIRONMENT_ID)")
    parser.add_argument("--force-no-environment-id", action="store_true",
                        help="Skip environment ID check (may create duplicate environments)")
    parser.add_argument("--token", help="API token (overrides CYBERWAVE_API_KEY)")
    parser.add_argument("--mode", choices=["simulation", "live"], default="simulation",
                        help="Target mode (default: simulation)")
    parser.add_argument("--json", action="store_true", help="Output in JSON where supported")
    parser.add_argument("--verbose", "-v", action="store_true",
                        help="Enable MQTT/SDK debug logging")
    parser.add_argument("--completion", metavar="SHELL", choices=["bash"],
                        help="Print shell completion script and exit (supported: bash)")

    sub = parser.add_subparsers(dest="command", required=False)

    # joints
    p = sub.add_parser("joints", help="Show all joint states")
    p.set_defaults(func=cmd_joints)

    # joint-get
    p = sub.add_parser("joint-get", help="Get a single joint value")
    p.add_argument("name", help="Joint name (run 'joints' to list)")
    p.set_defaults(func=cmd_joint_get)

    # joint-set
    p = sub.add_parser("joint-set", help="Set a joint value")
    p.add_argument("name", help="Joint name (run 'joints' to list)")
    p.add_argument("value", type=float, help="Target value")
    p.add_argument("--radians", action="store_true", help="Interpret value as radians (default: degrees)")
    p.set_defaults(func=cmd_joint_set)

    # forward
    p = sub.add_parser("forward", help="Move forward by metres")
    p.add_argument("metres", type=float, help="Distance in metres (e.g. 1.0)")
    p.add_argument("--speed", "-s", type=float, default=0.3, help="Linear velocity in m/s (default: 0.3)")
    p.set_defaults(func=cmd_forward)

    # backward
    p = sub.add_parser("backward", help="Move backward by metres")
    p.add_argument("metres", type=float, help="Distance in metres (e.g. 0.5)")
    p.add_argument("--speed", "-s", type=float, default=0.3, help="Linear velocity in m/s (default: 0.3)")
    p.set_defaults(func=cmd_backward)

    # turn-left
    p = sub.add_parser("turn-left", help="Turn left by degrees")
    p.add_argument("degrees", type=float, help="Angle in degrees (e.g. 90)")
    p.add_argument("--speed", "-s", type=float, default=0.5, help="Angular velocity in rad/s (default: 0.5)")
    p.set_defaults(func=cmd_turn_left)

    # turn-right
    p = sub.add_parser("turn-right", help="Turn right by degrees")
    p.add_argument("degrees", type=float, help="Angle in degrees (e.g. 90)")
    p.add_argument("--speed", "-s", type=float, default=0.5, help="Angular velocity in rad/s (default: 0.5)")
    p.set_defaults(func=cmd_turn_right)

    # stop
    p = sub.add_parser("stop", help="Emergency stop — zero velocity immediately")
    p.set_defaults(func=cmd_stop)

    # pan
    p = sub.add_parser("pan", help="Set camera pan angle")
    p.add_argument("angle", type=float, help="Pan angle")
    p.add_argument("--joint", default="pt_base_link_to_pt_link1",
                   help="Pan joint name (default: pt_base_link_to_pt_link1)")
    p.add_argument("--radians", action="store_true", help="Interpret as radians (default: degrees)")
    p.set_defaults(func=cmd_pan)

    # tilt
    p = sub.add_parser("tilt", help="Set camera tilt angle")
    p.add_argument("angle", type=float, help="Tilt angle")
    p.add_argument("--joint", default="pt_link1_to_pt_link2",
                   help="Tilt joint name (default: pt_link1_to_pt_link2)")
    p.add_argument("--radians", action="store_true", help="Interpret as radians (default: degrees)")
    p.set_defaults(func=cmd_tilt)

    # capture
    p = sub.add_parser("capture", help="Capture a camera frame")
    p.add_argument("--output", "-o", help="Output file path (default: ugv_capture.jpg)")
    p.add_argument("--burst", type=int, help="Number of frames to capture in burst mode")
    p.add_argument("--interval", type=int, default=100, help="Interval between burst frames in ms (default: 100)")
    p.add_argument("--edge", action="store_true",
                   help="Capture directly from edge device via MQTT (bypasses cloud)")
    p.add_argument("--timeout", type=float, default=5.0,
                   help="Timeout in seconds for edge capture (default: 5.0)")
    p.add_argument("--format", choices=["numpy", "bytes", "pil", "path"], default="path",
                   help="Output format for edge capture (default: path)")
    p.add_argument("--mock", action="store_true", help="Use mock frame (when camera unavailable)")
    p.set_defaults(func=cmd_capture)

    # camera-read
    p = sub.add_parser("camera-read", help="Read a frame as NumPy array or raw bytes")
    p.add_argument("--format", "-f", choices=["numpy", "bytes"], default="numpy",
                   help="Output format (default: numpy)")
    p.add_argument("--output", "-o", help="Save to file (.npy for numpy, raw bytes otherwise)")
    p.add_argument("--sensor-id", help="Sensor ID (default: first RGB sensor)")
    p.add_argument("--mock", action="store_true", help="Use mock frame (when camera unavailable)")
    p.set_defaults(func=cmd_camera_read)

    # camera-snapshot
    p = sub.add_parser("camera-snapshot", help="Save a camera snapshot to JPEG")
    p.add_argument("--output", "-o", help="Output file path (default: ugv_snapshot.jpg)")
    p.add_argument("--sensor-id", help="Sensor ID (default: first RGB sensor)")
    p.add_argument("--mock", action="store_true", help="Use mock frame (when camera unavailable)")
    p.set_defaults(func=cmd_camera_snapshot)

    # sensors
    p = sub.add_parser("sensors", help="Show sensors and capabilities")
    p.set_defaults(func=cmd_sensors)

    # position
    p = sub.add_parser("position", help="Set twin position in environment")
    p.add_argument("x", type=float, help="X coordinate (metres)")
    p.add_argument("y", type=float, help="Y coordinate (metres)")
    p.add_argument("z", type=float, help="Z coordinate (metres)")
    p.set_defaults(func=cmd_position)

    # rotation
    p = sub.add_parser("rotation", help="Set twin rotation (yaw) in environment")
    p.add_argument("yaw", type=float, help="Yaw angle in degrees")
    p.set_defaults(func=cmd_rotation)

    # info
    p = sub.add_parser("info", help="Show twin info and joint states")
    p.set_defaults(func=cmd_info)

    # workflows
    p = sub.add_parser("workflows", help="List available workflows")
    p.set_defaults(func=cmd_workflows)

    # workflow-trigger
    p = sub.add_parser("workflow-trigger", help="Trigger a workflow")
    p.add_argument("uuid", help="Workflow UUID")
    p.add_argument("--inputs", help="JSON string of workflow inputs")
    p.add_argument("--wait", action="store_true", help="Wait for workflow to complete")
    p.add_argument("--timeout", type=int, default=60, help="Wait timeout in seconds (default: 60)")
    p.set_defaults(func=cmd_workflow_trigger)

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    if args.completion:
        if args.completion == "bash":
            print(COMPLETION_BASH)
        sys.exit(0)

    if args.verbose:
        logging.basicConfig(
            level=logging.DEBUG,
            format="%(asctime)s %(name)s %(levelname)s %(message)s",
            datefmt="%H:%M:%S",
        )

    if not args.command:
        parser.print_help()
        sys.exit(1)

    try:
        args.func(args)
    except KeyboardInterrupt:
        print("\nInterrupted.")
        sys.exit(130)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
