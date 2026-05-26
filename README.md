# Bridge-aware hardware-constrained local CNOT rewrite

## Layout-aware update

The prototype now supports an explicit fixed logical-to-physical layout for
both `ours_bridge_rewrite` and `sabre_fixed`.

Example:

```bash
python run_experiment.py --fixed-layout 2,0,1,3
```

This means logical qubits are placed as:

- `q0 -> p2`
- `q1 -> p0`
- `q2 -> p1`
- `q3 -> p3`

If `--fixed-layout` is omitted, the original identity-layout behavior is kept.

这个小项目用于比较两类流程：

1. **SABRE baseline**：调用 Qiskit transpiler 的 SABRE routing。程序默认提供两种 SABRE：
   - `sabre_fixed`：固定 identity initial layout，然后让 SABRE 插入 SWAP/routing；
   - `sabre_auto`：让 SABRE 同时处理 layout + routing。
2. **ours_bridge_rewrite**：你的方法。它不是 routing，不插入 SWAP，不更新 mapping，而是：
   - 对硬件合法 CNOT 原样保留；
   - 对非邻接 CNOT 使用 bridge / path synthesis 改写成硬件合法 CNOT 序列；
   - 对改写后的局部窗口做 GF(2) 等价搜索化简；
   - 输出最终硬件合法的 CNOT-only 线路。

## 安装

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
```

## 运行

```bash
python run_experiment.py
```

输出结果会打印在终端，并保存到：

```text
results/raw_results.csv
results/summary_vs_sabre_fixed.csv
```

## 可调参数

```bash
python run_experiment.py --max-window 6 --max-bridge-depth 10 --seed 7
```

含义：

- `--max-window`：局部 GF(2) 重综合窗口大小；
- `--max-bridge-depth`：对非邻接 CNOT 做路径合法合成时的 BFS 最大深度；
- `--seed`：SABRE 随机种子；
- `--no-auto-sabre`：只保留 fixed-layout SABRE，不跑 auto-layout SABRE。

## 默认拓扑

代码在 `bridge_cnot/topologies.py` 中定义了以下双向拓扑。当前原型默认使用固定 identity mapping，因此只把 qubit 数相同的 benchmark 和 topology 配对比较：

- `line3`
- `line4`
- `line5`
- `ring4`
- `star5`
- `grid2x3`

## 默认 benchmark

代码在 `bridge_cnot/circuits.py` 中定义了几个小型 CNOT-only benchmark，例如：

- `b3_remote_02`
- `b3_remote_neighbor`
- `b3_double_remote_cancel`
- `b4_mixed_distance2`
- `b4_chain_interactions`
- `b5_several_distance2`
- `b6_grid_like`

这些 benchmark 故意包含一些在稀疏拓扑上非邻接的 CNOT，用于测试 bridge-aware 替换。

## 结果字段说明

`raw_results.csv` 中主要字段：

- `topology`：硬件拓扑；
- `benchmark`：测试线路；
- `method`：`original`、`sabre_fixed`、`sabre_auto` 或 `ours_bridge_rewrite`；
- `status`：是否运行成功；
- `cx`：输出线路中的 CX 数；
- `swap`：输出线路中的 SWAP 数；
- `cx_equiv`：CX 等价数，若仍有 SWAP，则按 `1 SWAP = 3 CX` 估算；
- `depth`：线路深度；
- `illegal_cx`：输出线路中不满足当前拓扑边约束的 CX 数；
- `note`：补充说明。

对于你的方法，理想结果应满足：

```text
method = ours_bridge_rewrite
status = ok
swap = 0
illegal_cx = 0
note contains GF2_equiv=True
```

## 方法边界

当前版本是原型验证版：

- 只处理 CNOT-only benchmark；
- 默认拓扑是双向 CNOT 拓扑；
- 不做完整 mapping/routing；
- 你的方法不会调用 SABRE；
- 对距离较远的 CNOT，会先在最短路径子图上做小深度 BFS 合成，超过 `--max-bridge-depth` 则该 case 失败。

如果后续要接近论文实验，可以继续扩展：

1. 加入更多 benchmark，例如 QFT 的 CNOT-only skeleton、random linear reversible circuits；
2. 加入有向拓扑，并显式处理 CNOT 方向代价；
3. 把 bridge 展开从单门扩展到整段 block 的整体合法重综合；
4. 增加噪声权重，比较 error-aware cost。
