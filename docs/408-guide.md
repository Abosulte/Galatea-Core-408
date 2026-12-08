# Galatea-Core 408 部署、WebUI 和模型使用手册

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
| 开始训练 | **启动与监控中枢 → 发起训练**，选择全新训练或 PTH 恢复。目标轮次取 10 的倍数，CPU 可先用 2 个 Worker，采集批次 256，PPO 小批次 64。 |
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
