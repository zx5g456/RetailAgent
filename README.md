# RetailAgent

**同一个售后请求，客服 Agent 连续处理三次，能否每次都改对订单？**

RetailAgent 用 [τ-bench](https://github.com/sierra-research/tau2-bench/tree/v2.0.0) 的模拟商店研究多轮对话中的工具调用。第一阶段先测官方 `llm_agent`，记录它在哪一步偏离用户意图。后续用同一批任务对比自研 Agent，观察每次改动对成功率和稳定性的影响。

## 当前进度

**第一阶段 · 建立基准**　[里程碑与实时进度](https://github.com/zx5g456/RetailAgent/milestone/1) · [实验设计与复盘方法](ROADMAP.md) · [自动检查](https://github.com/zx5g456/RetailAgent/actions)

已锁定版本，选好 10 个训练任务，提供了运行和汇总脚本。**下一步是 [#2 跑通 5 个场景](https://github.com/zx5g456/RetailAgent/issues/2)**。目前没有实测分数。

| 工作 | 交付物 |
| --- | --- |
| [#1 固定评测条件](https://github.com/zx5g456/RetailAgent/issues/1) | [任务与模型配置](baseline.json) · [运行入口](baseline.py) |
| [#2 检查环境](https://github.com/zx5g456/RetailAgent/issues/2) | 5 个场景各获得一条有效评分，零分也计入 |
| [#3 跟踪一次工具调用](https://github.com/zx5g456/RetailAgent/issues/3) | 一次用户请求如何变成数据库操作，以及如何评分 |
| [#4 重复评测](https://github.com/zx5g456/RetailAgent/issues/4) | 10 个任务 × 3 轮的脱敏汇总 |
| [#5 分析失误](https://github.com/zx5g456/RetailAgent/issues/5) | 找到最早偏差，给出下一次实验可验证的假设 |

## 本地运行

在仓库根目录执行。只看计划、跑单元测试用 Python 3.12 即可，无需联网或 API 密钥。

```powershell
python baseline.py smoke
python -m unittest -v
```

**验证环境**　需要 Git 和 [uv](https://docs.astral.sh/uv/getting-started/installation/)。首次检查会下载官方 v2.0.0 到 `.runtime/`，核对完整提交、训练集归属，再用上游锁文件安装依赖。该步骤不请求模型。

```powershell
python baseline.py smoke --dry-run
```

如果本机只有 Git 和 uv，可把命令开头的 `python` 换成 `uv run --no-project --python 3.12 python`。

**真实试跑**　先在终端环境中配置 `OPENAI_API_KEY`，确认有权使用配置中的模型。仅 `--run` 会发起模型调用，客服、模拟用户和部分评分都可能产生 API 费用。一次任务通常包含多次请求。

```powershell
python baseline.py smoke --run
python baseline.py smoke --view
python baseline.py smoke --summary
```

**重复评测**　完成一次对话复盘后，再独立执行下面三条命令。试跑数据单独保存，不计入正式汇总。

```powershell
python baseline.py baseline --dry-run
python baseline.py baseline --run
python baseline.py baseline --summary
```

同配置中断后可用原命令续跑。换模型、任务或种子前先将对应的 `runs/<profile>/` 移到本地归档位置，避免复用旧结果。脚本会检查结果元数据，拒绝重复记录和计划外的任务。缺少评分时仅显示诊断信息。

## 如何解读结果

- **单次成功率**取 30 次有效评分中得 1 分的比例。
- **三轮均成功的任务占比**取 10 个任务中连续三次都得 1 分的比例。
- 当前样本是从 Retail 英文训练集按业务场景挑选的小样本。结果只用于调试和同条件对比，不能作为官方排行榜成绩。

原始对话和工具参数仅保存在本地 `runs/`。完整评分汇总输出到 `experiments/baseline/summary.json`，人工复盘写入 `experiments/baseline/analysis.md`。提交前检查内容，避免公开密钥、用户资料和完整轨迹。
