# Galatea-Core 408 部署、WebUI 和模型使用手册

原生 Windows 11 GPU 续训见[迁移交接](#原生-windows-11-续训交接)。

使用 AMD 显卡时另见 [RX 9070 XT 训练指南](408-gpu.md) 和 [WebUI 完全指南](408-webui.md)。

本手册使用 Ubuntu 24.04 LTS x86-64、Python 3.12 和 CPU PyTorch。项目附带第四期卡池、2006 年 3 月禁限表、改订前效果脚本和大师规则 2020 内核。额外怪兽区关闭。

## 从空白电脑开始

1. 下载 Ubuntu 24.04 LTS Desktop x86-64 镜像，用启动盘工具写入 USB。备份目标磁盘现有数据，重启后在固件启动菜单选 USB。按安装界面选择语言、网络、安装磁盘和本地用户名。安装完成后拔掉启动盘并重启。 [Ubuntu Desktop 下载](https://ubuntu.com/download/desktop)

2. 打开终端，安装系统依赖。内核构建脚本会下载 Lua 源码。

   ```bash
   sudo apt update
   sudo apt install -y git curl ca-certificates build-essential python3 python3-venv
   ```

3. 获取 408 分支。远端分支发布前可直接进入交付的本地 checkout。

   ```bash
   mkdir -p ~/src
   cd ~/src
   git clone -b feat/408-mr5 https://github.com/Abosulte/Galatea-Core-408.git
   cd Galatea-Core-408
   git rev-parse HEAD
   ```

4. 创建隔离环境。锁定清单针对 Ubuntu x86-64 和 Python 3.12。

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   python -m pip install 'torch==2.9.1' --index-url https://download.pytorch.org/whl/cpu
   python -m pip install -r format408/requirements-linux-py312.txt
   python -m pip check
   python -c 'import torch; print(torch.__version__, torch.cuda.is_available())'
   ```

5. 仓库随附 Ubuntu x86-64 的 408 内核。需要从源码复现时执行以下命令。脚本按固定版本和摘要构建，成功后安装为项目根目录的 `ocgcore.so`。

   ```bash
   bash format408/build-core.sh
   ldd ./ocgcore.so
   nm -D ./ocgcore.so | grep galatea_408_zone_mask
   ```

6. 校验语义资源，运行实局规则测试和 RuleBot 压测。命令均从项目根目录执行。

   ```bash
   python main.py semantic-check
   python verify_408.py
   OMP_NUM_THREADS=2 python main.py play --num 20 --deck_dir ./decks/408
   ```

   项目会在运行时从随仓语义资产生成缓存 `semantic_lookup_v1.*`。如果需要重新提取当前脚本和生成向量，运行：

   ```bash
   HF_HOME="$PWD/.cache408" OMP_NUM_THREADS=4 python format408/build-semantics.py
   ```

7. 启动 WebUI 并打开浏览器。终端按 Ctrl+C 结束 WebUI。通过 GUI 启动的训练由训练管理页另行停止。 [本机 WebUI](http://127.0.0.1:8501)

   ```bash
   python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true
   ```

## WebUI 操作

| 要做的事 | 菜单和操作 |
| --- | --- |
| 加入卡组 | **资产与卡组管理 → 卡组与环境管理**。选环境池，上传 `.ydk` 后点 **执行保存**。也可复制到 `decks/408/`。 |
| 检查卡组 | 同页打开 **卡组兼容性预检**，点 **扫描全部卡组**。检查卡池、禁限表和分区。主卡组 40–60 张，融合怪兽放额外，额外与备牌各最多 15 张。 |
| 规则压测 | **启动与监控中枢 → 规则自检压测**，选择 RuleBot、卡组和局数后启动。 |
| 开始训练 | **启动与监控中枢 → 发起训练**，选择全新训练或 PTH 恢复。目标轮次取当前保存间隔的倍数（本地为 50），CPU 可先用 2 个 Worker，采集批次 256，PPO 小批次 64。 |
| 观测、停止训练 | **当前训练状态** 显示轮次、采集和日志。使用页面的停止操作。用已保存的 PTH 恢复。**训练流形图** 或 TensorBoard 显示损失和回报。 |
| 评估模型 | **启动与监控中枢 → 发起竞技**，P0 选择 PTH，P1 选择 RuleBot 或另一份 PTH。固定赛程可复用种子和卡组，并配对先后手。 |
| 查看对局 | 在竞技设置启用录像，完成后进入 **全息读心回放**。可查看动作和随局势变化的模型评分。 |
| 导出与搬运 | **资源同步中枢 → ONNX 引擎更新**可从 PTH 导出。**模型部署与打包 → 封装部署文件**生成 `.gkg`。接收端先准备相同 408 运行环境。 |

可用终端单独启动 [本机 TensorBoard](http://127.0.0.1:6006)。

```bash
tensorboard --logdir runs --host 127.0.0.1 --port 6006
```

## 命令行训练、恢复和竞技

以下用两份示例构筑运行 10 轮，用于验证采样、更新和保存。

```bash
python main.py train --dir ./models/408-smoke --deck_dir ./decks/408 \
  --batch_size 256 --mini_batch 64 --workers 2 --device cpu --no_compile \
  --additional-iterations 10 --league-weights 0.25 0 0 0.75
```

当前 Trainer 每 10 轮保存一次。用生成的第 10 轮文件评估、导出或继续训练。

```bash
model=./models/408-smoke/galatea_iter_10.pth
python main.py duel --p0 "$model" --device cpu --deck_dir ./decks \
  --num 20 --arena-mode benchmark --benchmark-seed 408 --policy-mode greedy \
  --p0-deck-source physical:408 --p1-deck-source same_deck
python main.py onnx-update --checkpoint "$model"
python main.py train --resume "$model" --deck_dir ./decks/408 \
  --batch_size 256 --mini_batch 64 --workers 2 --device cpu --no_compile \
  --target-iteration 20 --league-weights 0.25 0 0 0.75
```

## 模型能做什么

- **PTH** 保存策略、价值网络和恢复 PPO 所需状态。Galatea 按合法的 `.ydk` 起局，内核列出合法候选，模型评分或采样，由决斗循环提交动作。支持召唤、发动、连锁、选目标、攻击和结束阶段等决策。
- **ONNX** 将模型前向用于同一 Galatea 观测和动作协议。可在训练的历史对手路径中通过 ONNX Runtime 加速，也可由适配同一协议的调用方推理。竞技场与继续训练读取 PTH。
- **GKG** 用于搬运模型及协议资产。目标机器使用同一版本的卡库、Lua、词表、语义资产和 MR5 内核。加入异画时，把新卡 ID 和正确的 `alias` 原版 ID 写入 CDB，保持规则数据与原版一致，然后重启使用卡库的进程。合法性合并计算同名卡的主、额外和副卡组张数，模型按原版词元识别异画。
- 牌力评估使用固定赛程和留出牌组。短训与两套样例主要验证链路。本次运行路径为 Galatea 本地 BO1。接入外部客户端、联机和换备赛制需要相应集成。

## 常见故障

| 现象 | 排查 |
| --- | --- |
| 缺失 `galatea_408_zone_mask` | 使用分支随附的 `ocgcore.so`，或按构建步骤重编。 |
| 脚本摘要、卡库或词表冲突 | 看 `git status` 及 `format408/manifest.json`，恢复对应分支资产，再跑 `python verify_408.py`。 |
| 模型与语义资产不匹配 | 恢复训练该模型时的 408 语义资产，运行 `python main.py semantic-check`。 |
| ZeroMQ IPC 错误 | 在普通 Ubuntu 终端运行训练并检查用户对 `/tmp` 的权限。项目 Trainer 在 Linux 使用本地 IPC，同一项目一次运行一个 Trainer。 |
| 8501 已占用 | 更换 WebUI 命令中的端口并打开相应地址。 |

408 变更及实测见[项目报告](408-report.md)。上游功能见[快速指南](quickstart.md)和[部署包格式](deployment_packages.md)。

## 原生 Windows 11 续训交接

### 当前可用资产和验收缺口

本机为 Intel i5-14600K、32 GB RAM、Radeon RX 9070 XT。实体 Ubuntu 已验证 ROCm 训练。2026-12-10 本次交接时训练目标为第 5000 轮，最新落盘的完整示例是第 1700 轮。交接时请使用实际最新的完整检查点。当前本地代码有未提交改动（含每 50 轮保存以及冻结对手入口），原样迁移本地工作树，单独克隆 GitHub 不会带上这些改动。

PPO 的 `.pth` 包含权重、优化器和训练状态。Windows 继续训练要用 `--resume`。同轮次的 `.artifacts.json`、`.onnx` 和 `.onnx.data` 用于发现制品和历史对手推理。保留原始文件名，并复制要继续用于联盟的历史检查点套件。只迁移最新一套时，历史对手池会缩小。

**当前仓库的 `ocgcore.dll` 缺少 `galatea_408_zone_mask` 导出，不能用于这个 408 分支。** 已工作的 `ocgcore.so` 是 Linux 文件。Windows 端需要编译并验证专用 x64 DLL。AMD 文档列出 Windows 11、RX 9070 XT、Python 3.12 的 PyTorch ROCm 7.2.1 组合。项目的原生 Windows 训练仍需要实际通过验收。 [AMD Windows 支持矩阵](https://rocm.docs.amd.com/projects/radeon-ryzen/en/docs-7.2.1/docs/compatibility/compatibilityrad/windows/windows_compatibility.html) · [AMD 原生 Windows PyTorch 安装](https://rocm.docs.amd.com/projects/radeon-ryzen/en/docs-7.2.1/docs/install/installrad/windows/install-pytorch.html)

### 1. 在 Ubuntu 打包

等待最近的 PTH、清单和 ONNX 全部保存，然后用 WebUI 停止训练。将以下 `ITER` 改为实际轮次。命令使用当前机器已有的 `GALATEA408` U 盘，使用新的输出目录，保留 Ubuntu 侧原文件。必要时将 U 盘挂载点换成实际位置。

```bash
cd /home/llz/408-galatea/Galatea-Core-408
ITER=1700
USB=/media/llz/GALATEA408
OUT="$USB/galatea-native-win-$ITER"
(
set -e
test -d "$USB"
mkdir "$OUT"
mkdir "$OUT/models"
tar -czf "$OUT/Galatea-Core-408.tar.gz" \
  --exclude='./.git' --exclude='./.venv*' --exclude='./.cache408' \
  --exclude='./.galatea_train.lock*' --exclude='./models' \
  --exclude='./runs' --exclude='./system_logs' --exclude='./web_data' \
  --exclude='./ai_thoughts' --exclude='./replays' --exclude='./arena_benchmarks' \
  --exclude='./deploy_packages' --exclude='./.env*' --exclude='./.streamlit/secrets.toml' \
  --exclude='__pycache__' .
cp "models/408_iter_$ITER.pth" "models/408_iter_$ITER.artifacts.json" \
   "models/408_iter_$ITER.onnx" "models/408_iter_$ITER.onnx.data" "$OUT/models/"
(cd "$OUT" && sha256sum Galatea-Core-408.tar.gz models/* > SHA256SUMS.txt)
sync
)
```

如需保留整个历史池，在生成摘要前把需要的历史套件复制到同一个 `$OUT/models/`。源码压缩包含现用 CDB、Lua、禁限表、卡组、语义资产和构建补丁。若 `decks` 或 `script` 中存在指向仓库外的自定义软链接，先把对应资源作为普通文件复制到迁移副本。Ubuntu 系统 Python 环境、ROCm 驱动和运行锁都在 Windows 重新建立。

### 2. 在 Windows 准备工作区

先从 Windows 端准备 x64 Python 3.12、Git、Visual Studio Build Tools 的 **Desktop development with C++** 和 Windows SDK。驱动与 PyTorch wheel 使用 AMD 文档所列匹配组合。若选择 ROCm 7.2.1 示例，AMD 文档要求 Adrenalin 26.2.2。安装驱动、重启和权限确认由用户在 Windows 上完成。

PowerShell 示例假设 U 盘为 `E:`。先在准备好的新目录解包，核对 SHA-256。

```powershell
$Iter = 1700
$Transfer = "E:\galatea-native-win-$Iter"
$Project = "C:\Galatea\Galatea-Core-408"
New-Item -ItemType Directory -Path $Project
Set-Location $Project
Get-FileHash "$Transfer\Galatea-Core-408.tar.gz" -Algorithm SHA256
Get-Content "$Transfer\SHA256SUMS.txt"
py -3.12 -m tarfile --filter data -e "$Transfer\Galatea-Core-408.tar.gz" .
if ($LASTEXITCODE -ne 0) { throw "解包失败" }
New-Item -ItemType Directory -Path .\models
Copy-Item "$Transfer\models\*" .\models\
Get-FileHash ".\models\408_iter_$Iter.pth" -Algorithm SHA256
py -3.12 -m venv .venv-rocm-win
$Py = ".\.venv-rocm-win\Scripts\python.exe"
& $Py -m pip install --upgrade pip
```

在 AMD Windows PyTorch 安装页选择 PowerShell 命令，分别安装该版本的 ROCm SDK 和 AMD PyTorch wheel。每条 `pip install` 的开头改为 `& $Py -m pip install`。再运行以下命令。项目通用依赖清单为 `requirements.txt`，Linux 锁定清单仅用于参考。

```powershell
& $Py -m pip install -r requirements.txt
& $Py -m pip check
& $Py -c 'import torch; assert torch.version.hip and torch.cuda.is_available(); print(torch.__version__,torch.version.hip,torch.cuda.get_device_name(0)); x=torch.ones(4,device="cuda",requires_grad=True); (x*x).sum().backward(); print(x.grad.tolist())'
```

预期 PyTorch 显示 RX 9070 XT 并输出四个 `2.0`。如果依赖安装后 HIP 消失，先排查是否被其他依赖替换成了 CPU 或 NVIDIA wheel。先检查前后向，后续用实际 PPO 短跑验证 Windows 上的精度、进程和 IPC 路径。

### 3. 构建 Windows 408 DLL

现有 MSYS2 UCRT64 GCC 环境可在项目根目录运行 `.\format408\build-core-win.ps1`。脚本默认使用 `C:\msys64\ucrt64\bin`，可用 `-Toolchain` 指定其他 UCRT64 工具链目录。

给它这份手册、项目完整目录和下方任务说明。构建基线是 [ygopro-core 固定提交](https://github.com/Fluorohydride/ygopro-core/tree/5b97f8c4fb567c4e71716f5e11ba0e2a172b1981)，资源来源见 [SOURCES.md](../format408/SOURCES.md)。可联网时由它拉取基线与 Lua 5.4.8。离线需另带该 Git 提交的源码及 Lua 压缩包。构建脚本记录了 Lua 的 SHA-256。

1. 在独立构建目录应用 `format408/core.patch`。沿用现有 MR5、`0x200` 禁用额外怪兽区标志与融合选区行为。为新函数提供 Windows 导出（沿用上游导出宏，或用条件 `__declspec(dllexport)`）。保留 `extern "C"`、API 宽度、默认 C 调用约定。Lua 与内核的链接方式要匹配，包括 Lua 符号的 C/C++ 链接约定。
2. 用 MSVC x64 或经验证的 Windows x64 工具链生成 `ocgcore.dll`。记录可复现命令和工具链版本，优先静态链接 Lua。需要共享运行库时记录并检查具体依赖。先备份迁移副本中原来的 DLL。
3. 在 Visual Studio x64 Developer PowerShell 用 `dumpbin /exports .\ocgcore.dll` 确认 `galatea_408_zone_mask`、`create_duel` 等导出。检查 `dumpbin /dependents .\ocgcore.dll`，再用项目的 Windows Python 执行 `verify_408.py`。至少通过 Lua 全池初始化、卡组禁限表、手牌及异画校验、主怪兽区和额外区、融合操作。保留 DLL SHA-256 和验证输出。

### 4. 短跑恢复，再开始长训

先用一个约一轮的 GPU 短跑验证 6 Worker、样本配额、实际 PPO 更新及原优化器恢复。以下沿用 Ubuntu 的运行参数，建议首次测试时关闭编译和图捕获。操作目录仍为项目根目录。

```powershell
$env:OMP_NUM_THREADS = "2"
$env:MKL_NUM_THREADS = "2"
$Resume = ".\models\408_iter_$Iter.pth"
& $Py verify_408.py
& $Py main.py train --resume $Resume --additional-iterations 1 `
  --device cuda --workers 6 --batch_size 2048 --mini_batch 128 `
  --ppo-epochs 2 --gamma 0.998 --lr 0.0001 --entropy 0.03 `
  --gae_lambda 0.98 --clip_eps 0.2 --target-kl 0.02 --timeout 300 `
  --no_compile --use_onnx --inference-transport packed `
  --collection-allocation sample_quota --league-weights 0.15 0 0.25 0.60
```

确认输出中有恢复训练状态、有效样本、实际 PPO 更新。可从原检查点跑到下一个 50 的倍数，验证 Windows 生成的 PTH、清单及 ONNX，再从 Windows 生成的 PTH 恢复一轮。流程通过后，从选定的最新检查点启动，改用 `--target-iteration 5000` 并删除 `--additional-iterations 1`。若首次失败，保留完整日志，先根据失败阶段定位 Windows DLL、AMD PyTorch、Worker IPC 或 ONNX 导出。训练试验期间旧的 Ubuntu 检查点可随时用于回退。

WebUI 在验证后也可启动。浏览器访问 [本机 Core WebUI](http://127.0.0.1:8502)。

也可双击根目录的 `一键包启动Webui.bat`。本地部署会使用 `.venv-rocm-win` 并在端口 8502 启动或打开现有页面。选择「启动与监控中枢 → 当前训练状态」查看命令行或 WebUI 启动的训练。

```powershell
& $Py -m streamlit run app.py --server.address 127.0.0.1 --server.port 8502 --server.headless true
```

### 可直接交给 Windows 端 AI 的任务说明

> 请在这台 Windows 11 x64 上原生部署迁移来的 Galatea-Core-408，使用 RX 9070 XT。读本节和 format408 下的构建资料。先确认 Windows 版本、驱动、Python、可用编译器、实际项目路径及最新可恢复的 PTH。请实现可复现的 408 x64 DLL 构建、通过 verify_408.py、用 AMD PyTorch 实跑一次 GPU 前后向和 PPO 续训，最后验证一次新检查点保存及恢复。保留 MR5 无额外怪兽区和现有 408 资源，不使用 WSL2。请记录构建命令和验证日志，保留迁移来源文件，验证通过后再把目标设置到 5000。涉及驱动安装或重启时，先告诉我需要完成的本机操作。
