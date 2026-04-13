# Robot CLI

Remote control your robot via the Cyberwave Python SDK from the command line.

## Bash Completion

Enable tab-completion for all commands and options:

```bash
eval "$(python ugv_ctl.py --completion bash)"
```

To make it permanent, add that line to your `~/.bashrc`:

```bash
echo 'eval "$(python ugv_ctl.py --completion bash)"' >> ~/.bashrc
```

Completion covers:
- All subcommands (`ugv_ctl.py <TAB>`)
- Global options (`--twin-id`, `--token`, `--mode`, `--json`)
- `--mode` values (`simulation`, `live`)
- Per-command flags (e.g. `capture --output`, `--burst`, `--edge`)

## Setup

```bash
pip install cyberwave>=0.4.1
```

### Option 1 — `.env` file (recommended)

Create a `.env` file in the same directory as `ugv_ctl.py`:

```bash
CYBERWAVE_API_KEY="your_token_here"
CYBERWAVE_TWIN_ID="your-twin-uuid"
CYBERWAVE_ENVIRONMENT_ID="your-env-uuid"
```

The CLI loads `.env` automatically from the current working directory. No extra dependencies needed.
The `.env` file is git-ignored — your credentials stay local.

### Option 2 — Environment variables

```bash
export CYBERWAVE_API_KEY="your_token_here"
export CYBERWAVE_TWIN_ID="your-twin-uuid"
export CYBERWAVE_ENVIRONMENT_ID="your-env-uuid"
```

### Option 3 — CLI flags

```bash
python ugv_ctl.py --token YOUR_TOKEN --twin-id UUID --environment-id ENV_UUID joints
```

**Priority**: CLI flags > environment variables > `.env` file.

## Commands

| Command | What it does | Example |
|---------|-------------|---------|
| `joints` | Read all joint states | `ugv_ctl.py joints --json` |
| `joint-get NAME` | Read one joint | `ugv_ctl.py joint-get pt_base_link_to_pt_link1` |
| `joint-set NAME VAL` | Set a joint (degrees) | `ugv_ctl.py joint-set shoulder_pan 45` |
| `forward DIST` | Move forward (metres) | `ugv_ctl.py forward 1.0` |
| `backward DIST` | Move backward (metres) | `ugv_ctl.py backward 0.5` |
| `turn-left DEG` | Turn left (degrees) | `ugv_ctl.py turn-left 90` |
| `turn-right DEG` | Turn right (degrees) | `ugv_ctl.py turn-right 45` |
| **`stop`** | **Emergency stop** | **`ugv_ctl.py stop`** |
| `pan ANGLE` | Camera pan (degrees) | `ugv_ctl.py pan 30` |
| `tilt ANGLE` | Camera tilt (degrees) | `ugv_ctl.py tilt -15` |
| `capture` | Grab a camera frame | `ugv_ctl.py capture -o photo.jpg` |
| `capture --edge` | Edge capture via MQTT | `ugv_ctl.py capture --edge -o photo.jpg` |
| `camera-read` | Read frame as NumPy/bytes | `ugv_ctl.py camera-read --mock` |
| `camera-snapshot` | Save JPEG snapshot | `ugv_ctl.py camera-snapshot -o snap.jpg` |
| `sensors` | Show sensors and capabilities | `ugv_ctl.py sensors` |
| `position X Y Z` | Set twin position in env | `ugv_ctl.py position 1.0 0.0 0.5` |
| `rotation YAW` | Rotate twin in env | `ugv_ctl.py rotation 90` |
| `info` | Twin info + joints | `ugv_ctl.py info` |
| `workflows` | List workflows | `ugv_ctl.py workflows` |
| `workflow-trigger UUID` | Fire a workflow | `ugv_ctl.py workflow-trigger UUID --wait` |

**IMPORTANT**: `forward`, `backward`, `turn-left`, `turn-right` set **velocity**, not distance!
The robot keeps moving until you send `stop`. Always have `stop` ready.

## Edge Capture

The `capture --edge` flag uses `robot.edge_photo()` — a direct MQTT capture from the edge device that bypasses the cloud REST API entirely. This is faster and works even when cloud connectivity is limited, as long as you have MQTT connectivity to the robot.

```bash
# Capture from edge device and save to file
ugv_ctl.py capture --edge -o photo.jpg

# Capture as NumPy array
ugv_ctl.py capture --edge --format numpy -o frame.npy

# With custom timeout (default 5s)
ugv_ctl.py capture --edge --timeout 10 -o photo.jpg
```

Not all edge drivers support the `take_photo` MQTT command. If the request times out, fall back to the cloud-based `capture` (without `--edge`).

## Global Options

| Option | Description |
|--------|-------------|
| `--twin-id UUID` | Override `CYBERWAVE_TWIN_ID` env var |
| `--environment-id UUID` | Override `CYBERWAVE_ENVIRONMENT_ID` env var |
| `--force-no-environment-id` | Skip environment ID check |
| `--token TOKEN` | Override `CYBERWAVE_API_KEY` env var |
| `--mode simulation\|live` | Target mode (default: `simulation`) |
| `--json` | Output in JSON where supported |
| `--verbose` / `-v` | Enable MQTT/SDK debug logging |

## Simulation vs Live

Default mode is **simulation** — commands go to the digital twin only. When you are ready to command the physical robot:

```bash
ugv_ctl.py --mode live forward 0.5
```

## Joint Names

Joint names are robot-specific, defined in each robot's URDF/manifest. Run `ugv_ctl.py joints` to discover the available joints for your robot.

The `pan` and `tilt` commands accept a `--joint` flag to override the default joint name:

```bash
# Default joint names (UGV Beast)
ugv_ctl.py pan 30                          # uses pt_base_link_to_pt_link1
ugv_ctl.py tilt -15                        # uses pt_link1_to_pt_link2

# Custom joint name
ugv_ctl.py pan 30 --joint shoulder_pan     # for a different robot
```
