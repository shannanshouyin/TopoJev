# Installing and running TopoActNav

[Overview](../README.md) · [Method](METHOD.md) · [Results](RESULTS.md) · [ObjectNav](BENCHMARKS.md)

## Get the code

```bash
git clone https://github.com/shannanshouyin/TopoActNav.git
cd TopoActNav
```

If you cloned the repository under its previous name, run `git remote set-url origin https://github.com/shannanshouyin/TopoActNav.git` inside the existing checkout. You can keep its directory name and existing `TOPOJEV_*` environment variables.

## Environment

The VLN runs used Linux x86-64, Python 3.7.12, PyTorch 1.9.1+cu111, torchvision 0.10.1+cu111, Habitat-Lab and headless Habitat-Sim 0.1.7, NumPy 1.20.3 and CMake 3.14.0. The reported hardware was an NVIDIA RTX 3060 with 12 GB of memory. These pins describe the evaluation environment. They depend on the availability of older packages.

Run the following from the repository root. Keep the simulator in its own environment.

```bash
conda env create -f configs/environment-rsi.yml
conda activate rsi
bash scripts/install_python_dependencies.sh
bash scripts/install_cmake.sh
export LD_LIBRARY_PATH="$CONDA_PREFIX/lib:${LD_LIBRARY_PATH:-}"
python scripts/check_environment.py
```

The checker tests native imports in separate processes before loading the navigation stack. Use the provided entry points to preserve the simulator and TensorFlow import order.

## Scenes, tasks and frozen weights

Obtain [Matterport3D](https://niessner.github.io/Matterport/) scenes and the relevant continuous-navigation tasks under their providers' terms. The evaluation uses encoded instructions, reference trajectories, pretrained encoders and task-specific checkpoints. No datasets or checkpoints are distributed here. If you already have the compatible resource bundle, place its `data/` and `pretrained/` trees at the repository root. The evaluation code expects these paths.

| Purpose | Relative path |
|---|---|
| Scene geometry | `data/scene_datasets/mp3d/<scene>/<scene>.glb` |
| Depth encoder | `data/ddppo-models/gibson-2plus-resnet50.pth` |
| Shared encoder | `pretrained/r2r_rxr_ce/mlm.sap_habitat_depth/store2/model_step_367500.pt` |
| R2R tasks and references | `data/datasets/R2R_VLNCE_v1-3_preprocessed_xlmr/val_unseen/val_unseen{,_gt}.json.gz` |
| R2R waypoint weights | `data/wp_pred/check_cwp_bestdist_hfov90` |
| R2R checkpoint | `data/logs/checkpoints/release_r2r_grpo/store/ckpt.iter270.pth` |
| RxR tasks and references | `data/datasets/RxR_VLNCE_v0_enc_xlmr/val_unseen/val_unseen_guide{,_gt}.json.gz` |
| RxR waypoint weights | `data/wp_pred/check_cwp_bestdist_hfov63` |
| RxR checkpoint | `data/logs/checkpoints/release_rxr_grpo/store/ckpt.iter1320.pth` |

Each task row represents two files. Use the [SHA-256 manifest](../configs/assets.json) to check the exact files used for these experiments. Load only trusted checkpoints. CLIP weights are extracted locally from each task checkpoint and cached by content hash in `work/gpt_vln/`.

```bash
# Choose the task you have prepared.
python scripts/check_assets.py r2r --verify
python scripts/check_assets.py rxr --verify
```

## Evaluation presets

Every command in this table runs a local **preflight** by default. It checks task membership, reference trajectories, scenes and configuration, then writes the resolved protocol. No model request or simulator rollout takes place.

| Command | Evaluation |
|:--|:--|
| `python scripts/evaluate.py base` | Native100, graph and visual memory |
| `python scripts/evaluate.py routeskills` | Native100, RouteSkills only |
| `python scripts/evaluate.py mv` | Native100, 3D MV only |
| `python scripts/evaluate.py panorama` | Native100, RouteSkills + 3D MV |
| `python scripts/evaluate.py single` | Native100, RouteSkills + aligned WP + elevation-aware MV |
| `python scripts/evaluate.py base --full` | All 1,839 R2R-CE validation episodes, Base |
| `python scripts/evaluate.py panorama-v20 --full` | All 1,839 episodes, report configuration |
| `python scripts/evaluate.py rxr-base` | 100 US English RxR-CE guide instructions |
| `python scripts/evaluate.py rxr-tryout --full` | Experimental local collision recovery on 1,223 US English guide instructions |

The paper calls both structured implementations **RouteSkills**. The full R2R-CE run used version 2.0. The primary Native100 panorama and single-view runs used 2.1, which ties evidence IDs to the observation that captured them. Changing the preset to `panorama --full` selects 2.1 for the full split. The early Base and RouteSkills-only numbers are historical measurements. Changing the model or implementation may affect results.

For single-view ablations, run `python scripts/run_r2r_100.py single A` and substitute B, C or D as needed. Its `--run` flag goes **before** the mode. The [preset mapping](../scripts/run_r2r_100.py) also retains the earlier H run and the panoramic MV 2.0 ablation. To evaluate custom tasks, pass `--subset path/to/ids.json` to the unified launcher with a nonempty JSON array of unique episode IDs.

## Model access

The main evaluation presets require a multimodal Responses-compatible endpoint with image inputs, structured JSON output and a matching returned model ID. The reported identifier `gpt-6.2-sol` is provider-specific. Set the ID your endpoint supports before preflight. The protocol records the choice.

```bash
export TOPOJEV_BASE_URL="https://your-gateway.example/v1"
export TOPOJEV_MODEL="gpt-6.2-sol"
read -rs -p "API key: " TOPOJEV_API_KEY
export TOPOJEV_API_KEY
```

Set the key and URL together. Alternatively, leave both unset and fill a private `api.txt` using [api.example.txt](../api.example.txt). The file format expects an `sk-` key. Keep credentials and outputs out of version control. A live run sends instructions and scene observations to the configured provider and may incur charges.

## Run and resume

Start with one R2R-CE episode. The two commands use the same output directory. Only the second command makes model requests.

```bash
mkdir -p work
printf '["7"]\n' > work/one.json
python scripts/evaluate.py panorama --subset work/one.json --output work/first
python scripts/evaluate.py panorama --subset work/one.json --output work/first --gpu 0 --run
```

Inspect `requested_subset.json`, `harness_protocol.json`, `config.yaml`, the individual `episodes/<id>/result.json` files and `summary.json`. A finished run has `complete=true` and matching `completed` and `expected` counts. Keep the output paths stable. Changing the model, sources, task IDs or preset requires a fresh output directory.

Resume by repeating the same command. Completed episodes are skipped. After an interrupted panoramic run, inspect any episode folder without a final result and move it under the run's `incomplete_attempts/<unique-batch>/` before retrying. The single-view runner archives partial attempts automatically. A `PAUSE` file in the run directory prevents a new episode from starting. Logs can contain task instructions, images and model outputs.

## Offline checks

```bash
python -m unittest discover -s tests
bash scripts/test_offline.sh
```

The first suite uses only the Python standard library. The second needs the VLN environment and runs the navigation, protocol and planner tests without remote model calls. The [ObjectNav guide](BENCHMARKS.md) describes the separate simulator and pilot data.
