# Exercise 2297：联合校勘缺图后的公开目录决策

本工作树从起点提交 `3e6ba39` 另建（分支 `task-2297-public-catalog`），保留原陶模练习与
`baseline_checks/layers.py`，并新增一个标准库实现的目录编目规则包 `catalog2297/`。

## 直接结论

- **还能进入公开目录的是甲社今晚已实收、且外轮廓可独立鉴定的复制品/正式外圈条目**：
  `REP-A-OUTLINE-CONTOUR` → `ENTRY-A-OUTLINE` → 正式引文号
  `CITE-2297-A-OUTLINE-001`。其引用范围仅限可靠外圈，不包含明晚才实收的合校内纹。
- **同格式局部别名 `REP-A-LOCAL-ALIAS` 不能凭 SVG 格式相同或名称相似被认成完整实收**：
  声称完整陶片的 `ENTRY-A-LOCAL-ALIAS-COMPLETE` 被阻断，代码为
  `LOCAL_ALIAS_FORMAT_SIMILARITY_NOT_COMPLETE_RECEIPT` 与
  `EVIDENCE_SCOPE_DOES_NOT_SUPPORT_COMPLETE_WHOLE`。同一别名若显式标为局部见证，
  可作为 `CITE-2297-A-LOCAL-PARTIAL-001` 受限条目保存。
- **学者明早可以拿到正式引文**：使用 `CITE-2297-A-OUTLINE-001`；此前已刊独立款识
  `CITE-A-INSCRIPTION-2026-114` 也仍可按原范围引用。
- **对照馆明早不能把这些记录登记成一件两社共同校勘作品**：共同整图缺少
  `IMG-JOINT-INNER`，早晨闸门返回 `JOINT_INNER_PATTERN_NOT_RECEIVED` /
  `COMMON_WITNESS_NOT_RECEIVED`。
- **正确路线是分离两个号段**：立即刊发范围受限的甲外圈普通条目，满足明早引用；
  保留唯一联合卷号 `VOL-2297-JOINT-01` 与共同编号 `COMMON-2297-JOINT-01`，
  等明晚 20:15 内纹实际实收、链和指纹通过后，在 21:00 发布 `CITE-2297-JOINT-001`，
  对照馆于 21:05 登记恰好一件作品 `CMP-WORK-2297-COMMON-01`。
- 旧独立款识留在 `VOL-INDEP-A-01`；后续补链只保存出处，尝试把它换回共同编号会得到
  `SUPPLEMENT_CANNOT_REENTER_COMMON_NUMBER`。查阅级别从 `public` 改为
  `research_reading` 只改变当前检索/调阅投影；学者已取得的
  `CITE-2297-A-OUTLINE-001` 收据仍记录签发时 `public`，引文号和原范围不回写。

## 运行

```bash
cd /workspace/catalog-2297

# 起点基线：缺独立原图只挡 ORD-MISSING，ORD-NORMAL 照常 ready
python3 baseline_checks/layers.py

# 2297 短决策检查（含断言）
python3 baseline_checks/catalog_decision.py

# 重建确定性案例（SVG SHA-256 + 10 段模拟链）
python3 scripts/build_catalog_case.py

# 只验链
python3 -m catalog2297 verify

# 打印早晨/明晚决策摘要
python3 -m catalog2297 decide

# 生成完整 JSON/Markdown/正式条目/补链/对照馆登记
python3 -m catalog2297 run --output-dir output/catalog2297

# 全部测试：原 11 个 + 新增 9 个
python3 -m unittest discover -s tests -v
```

## 产物

- `examples/catalog-case.json`：两社、模拟链、实图、收据时间、区域见证、候选条目、
  唯一卷号/共同编号、既有独立款识和时间线。
- `examples/catalog-originals/*.svg`：5 份确定性 SVG 实图/别名样本，均绑定 SHA-256。
- `catalog2297/core.py`：时间点证据闸门、指纹/链校验、发布、读者引文收据、权限投影、
  补链、共同编号不可回写、对照馆登记和完整场景。
- `tests/test_catalog2297.py`：9 个新增测试。
- `output/catalog2297/catalog-2297-report.md`：人读结论与时间线。
- `output/catalog2297/catalog-2297-decision.json`：完整可核验报告和状态。
- `output/catalog2297/publications/`：真实发布的目录条目 JSON。
- `output/catalog2297/comparison/comparison-registrations.json`：对照馆登记。
- `output/catalog2297/supplement-links.json`：之后发布的补链出处。

## 规则映射

| 题面要求 | 实现/验证 |
| --- | --- |
| 另作 Git 工作树 | `/workspace/catalog-2297`，分支 `task-2297-public-catalog` |
| 缺图只挡对应旧单 | 原 `baseline_checks/layers.py` 与原 11 测试保持通过；2297 中缺内纹只挡共同条目 |
| 当时确实收到哪份实图 | `received_at <= as_of` + 原文件 SHA-256 + 链锚点 + `evidence_snapshot` |
| 哪块只是局部见证 | `witness_scope`、`PARTIAL_WITNESS_SCOPE_RECORDED` 和显式局部条目 |
| 外轮廓可形成正式条目 | `ENTRY-A-OUTLINE` 已发布并签发引文 |
| 同格式别名不是完整实收 | `LOCAL_ALIAS_FORMAT_SIMILARITY_NOT_COMPLETE_RECEIPT` |
| 编目馆独占签字数/级别/共同号 | `catalog_authority`；发布记录保存 `exhibition_signature_char_count` 与访问级别 |
| 保存正式条目和后补链 | 不可变 publication + `supplement-links.json` |
| 按号取得拓片和引用范围 | `issue_reader_citation` / `query_citation` / 报告中的 reader receipt |
| 权限变化不回写原引文号 | 事件式 `ACCESS_LEVEL_CHANGED`，旧 receipt 保持 `access_level_at_issue` |
| 唯一卷号和共同见证 | `VOL-2297-JOINT-01` / `COMMON-2297-JOINT-01`，最终共同出版物和对照作品均为 1 |
| 独立款识后补属另一卷 | `VOL-INDEP-A-01` 与补链；`SUPPLEMENT_CANNOT_REENTER_COMMON_NUMBER` |
| 所选入口真正刊发 | `python3 -m catalog2297 run` 写出 5 份 publication、报告和登记文件 |
