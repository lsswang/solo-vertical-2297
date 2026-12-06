# 两地方志社陶器拓片联合校勘、公开编目与引用时效案 — 2297 核验报告

- 链校验：通过（10 段）
- 基线 `layers.py`：returncode=0；Missing independent drawing stays blocked without blocking the complete ordinary order.

## 结论

1. **哪件复制品可入公开目录**：少图时进入公开目录的是已实收且可独立鉴定的甲外圈复制品/正式外圈条目；同格式局部别名只能作局部见证，不能冒充完整实收。
2. **学者明早能否引用**：能：使用 CITE-2297-A-OUTLINE-001（或原独立款识 CITE-A-INSCRIPTION-2026-114），引用范围不得扩展到未到内纹和共同整图。
3. **对照馆明早是否登记共同校勘作品**：不能：对照馆不会把现有外圈/独立款识登记成一件两社共同校勘作品。
4. **完整合刊后的结果**：明晚内纹实收并验链后，COMMON-2297-JOINT-01 / VOL-2297-JOINT-01 才发布为唯一共同整图条目；对照馆据此登记恰好一件共同校勘作品。后续补链只证明出处，不把旧独立款识换回共同编号。

## 时间线与闸门

| 时点 | 对象 | 结果 | 关键代码 |
| --- | --- | --- | --- |
| 2026-12-06 晚 | 甲可靠外圈 ENTRY-A-OUTLINE | ready → 已刊发 | `OUTER_CONTOUR_ENTRY_SCOPE_VALID` |
| 2026-12-06 晚 | 乙对照件 ENTRY-B-COMPARISON | ready → 已刊发 | `ORIGINAL_RECEIPT_VERIFIED` |
| 2026-12-07 08:45 | 同格式局部别名声称整图 | blocked | `LOCAL_ALIAS_FORMAT_SIMILARITY_NOT_COMPLETE_RECEIPT` |
| 2026-12-07 08:45 | 局部别名显式局部见证 | ready（warning） | `PARTIAL_WITNESS_SCOPE_RECORDED` |
| 2026-12-07 08:45 | 两社共同整图 ENTRY-JOINT-COMMON | blocked | `JOINT_INNER_PATTERN_NOT_RECEIVED` |
| 2026-12-07 10:00 | 同一外圈页查阅级别变更 | current projection changed | `ACCESS_LEVEL_CHANGED` |
| 2026-12-07 20:15 | 合校内纹实收 | joint evaluation ready | `COMMON_WITNESS_RECEIVED` |
| 2026-12-07 21:00 | 共同整图刊发 | published | `CATALOG_ENTRY_PUBLISHED` |
| 2026-12-07 21:05 | 对照馆登记 | one joint work | `COMPARISON_JOINT_WORK_REGISTERED` |

## 不可回写与唯一卷号

- 学者明早取得的外圈引文号：`CITE-2297-A-OUTLINE-001`；
  其签发时查阅级别为 `public`，
  变更后当前级别为 `research_reading`，引文号和范围未变。
- 旧独立款识 `CITE-A-INSCRIPTION-2026-114` 仍在 `VOL-INDEP-A-01`，共同编号保持空值；补链尝试结果：`SUPPLEMENT_CANNOT_REENTER_COMMON_NUMBER`。
- 唯一联合卷号：`VOL-2297-JOINT-01`；共同出版物数：1；对照馆共同作品数：1（`CMP-WORK-2297-COMMON-01`）。

