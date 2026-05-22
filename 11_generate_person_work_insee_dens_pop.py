import os
import re
import unicodedata
from collections import Counter
from typing import Dict, List, Optional, Tuple

import polars as pl


PARQUET_PATH = "/Users/fengzhonghui/Desktop/MOBIS/1002/all.household.trips.with_persons.with_tuu_home.parquet"
# 顶部：路径与规则文件回退
RULES_XLSX_PATH = "/Users/fengzhonghui/Desktop/MOBIS/1002/insee_mappings/home_label_libgeo_rules_combined.xlsx"
RP_XLSX_PATH = "/Users/fengzhonghui/Desktop/MOBIS/Zahavi_script/insee_rp_hist_1968.xlsx"
OUTPUT_XLSX = "/Users/fengzhonghui/Desktop/MOBIS/1002/insee_mappings/work/person_work_insee_dens_pop.xlsx"

def normalize_name(s: str) -> str:
    if s is None:
        return ""
    s = s.strip().lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"\bst[\s\-]", "saint ", s)
    s = re.sub(r"^st[\s\-]", "saint ", s)
    s = re.sub(r"[^a-z0-9]", "", s)
    return s

# 规则读取：放宽标签列名以兼容现有规则文件（仍然只处理工作地数据）
def read_combined_rules_xlsx(path: str) -> Dict[str, str]:
    import pandas as pd
    if not os.path.exists(path):
        raise FileNotFoundError(f"未找到两列规则 xlsx: {path}")
    df = pd.read_excel(path, engine="openpyxl")
    cols = {c.strip(): c for c in df.columns}

    label_candidates = [
        "person_work_insee_name",
        "work_label",
        "work_insee_name",
        # 兼容常见列名（若规则表是 home 版本也能用作映射源）
        "person_home_insee_name",
        "home_label",
        "label",
        "name",
    ]
    label_col_key = next((cand for cand in label_candidates if cand in cols), None)
    if label_col_key is None or "libgeo" not in cols:
        raise ValueError("规则文件需包含标签列（如 'person_work_insee_name'/'work_label'/'label' 等）以及 'libgeo' 两列")

    mapping = {}
    for _, r in df.iterrows():
        lbl = r[cols[label_col_key]]
        libgeo = r[cols["libgeo"]]
        ln = normalize_name(str(lbl)) if pd.notna(lbl) else ""
        if ln and pd.notna(libgeo) and ln not in mapping:
            mapping[ln] = str(libgeo)
    return mapping

def read_insee_density_xlsx(path: str) -> Dict[str, List[Tuple[int, float]]]:
    import pandas as pd
    if not os.path.exists(path):
        raise FileNotFoundError(f"未找到 INSEE 历史 xlsx: {path}")
    sheets = pd.read_excel(path, engine="openpyxl", sheet_name=None, header=None)

    def norm_token(s) -> str:
        if s is None:
            return ""
        s = str(s).strip().lower()
        s = unicodedata.normalize("NFKD", s)
        s = "".join(c for c in s if not unicodedata.combining(c))
        s = re.sub(r"[^a-z0-9]", "", s)
        return s

    year_syns = {"an", "annee"}
    dens_syns = {
        "dens_pop", "denspop", "densite", "densitepop",
        "densitepopulation", "densitehabkm2", "densitehab", "densitedepopulation"
    }
    libgeo_syns = {"libgeo", "libellegeo", "libellegeographique", "libgeographique"}

    libgeo_map: Dict[str, List[Tuple[int, float]]] = {}
    found_any = False

    for sheet_name, raw in sheets.items():
        if raw is None or raw.empty:
            continue

        header_row_idx = None
        nrows = min(50, len(raw))
        for i in range(nrows):
            row_vals = list(raw.iloc[i].tolist())
            token_set = set(norm_token(x) for x in row_vals)
            has_libgeo = any(t in token_set for t in libgeo_syns)
            has_year = any(t in token_set for t in year_syns)
            has_dens = any(t in token_set for t in dens_syns)
            if has_libgeo and has_year and has_dens:
                header_row_idx = i
                break

        if header_row_idx is None:
            continue

        header_vals = list(raw.iloc[header_row_idx].tolist())
        col_idx = {"libgeo": None, "an": None, "dens_pop": None}
        for idx, val in enumerate(header_vals):
            nm = norm_token(val)
            if col_idx["libgeo"] is None and nm in libgeo_syns:
                col_idx["libgeo"] = idx
            elif col_idx["an"] is None and nm in year_syns:
                col_idx["an"] = idx
            elif col_idx["dens_pop"] is None and nm in dens_syns:
                col_idx["dens_pop"] = idx

        if None in col_idx.values():
            continue

        data_rows = raw.iloc[header_row_idx + 1:].reset_index(drop=True)
        lib_series = data_rows.iloc[:, col_idx["libgeo"]]
        year_series = data_rows.iloc[:, col_idx["an"]]
        dens_series = data_rows.iloc[:, col_idx["dens_pop"]]

        for j in range(len(data_rows)):
            lib = lib_series.iloc[j]
            y = year_series.iloc[j]
            d = dens_series.iloc[j]
            if pd.isna(lib) or pd.isna(y) or pd.isna(d):
                continue

            lib_str = str(lib).strip()
            # 年份解析
            try:
                year_int = int(str(y).strip().split(".")[0])
            except Exception:
                try:
                    year_int = int(re.sub(r"[^0-9]", "", str(y)))
                except Exception:
                    continue

            s = str(d).replace("\xa0", "").replace(" ", "").replace(",", ".")
            try:
                dens_f = float(s)
            except Exception:
                continue

            libgeo_map.setdefault(lib_str, []).append((year_int, dens_f))
        found_any = True

    if not found_any:
        raise ValueError("未能在 INSEE 文件中自动识别包含 'libgeo'/'an'/'dens_pop' 的表/表头。")

    for lib in list(libgeo_map.keys()):
        series = libgeo_map[lib]
        tmp = {}
        for y, d in series:
            tmp[y] = d
        libgeo_map[lib] = sorted(((y, d) for y, d in tmp.items()), key=lambda x: x[0])

    return libgeo_map

# 新增：读取已输出 xlsx 的 missing_rules sheet 作为“最后一次”匹配来源
def read_missing_rules_xlsx(path: str) -> Dict[str, str]:
    import pandas as pd
    mapping: Dict[str, str] = {}
    if not os.path.exists(path):
        return mapping
    try:
        df = pd.read_excel(path, engine="openpyxl", sheet_name="missing_rules")
    except Exception:
        return mapping
    # 需要包含 person_work_insee 与 libgeo 两列；只用用户手工补完的 libgeo
    if "person_work_insee" not in df.columns or "libgeo" not in df.columns:
        return mapping
    for _, r in df.iterrows():
        lbl = r["person_work_insee"]
        libgeo = r["libgeo"]
        if pd.notna(lbl) and pd.notna(libgeo):
            ln = normalize_name(str(lbl))
            lg = str(libgeo).strip()
            if ln and lg and ln not in mapping:
                mapping[ln] = lg
    return mapping

YEAR_RE = re.compile(r"(19[6-9]\d|20\d{2})")

def extract_year_from_value(v: object) -> Optional[int]:
    if v is None:
        return None
    s = str(v)
    m = YEAR_RE.search(s)
    if not m:
        return None
    try:
        return int(m.group(1))
    except Exception:
        return None

def infer_year_per_label(df_parquet: pl.DataFrame, label_col: str, region_person_id_col: str) -> Tuple[Dict[str, int], Optional[int]]:
    years_by_label: Dict[str, List[int]] = {}
    all_years: List[int] = []
    for r in df_parquet.select([label_col, region_person_id_col]).iter_rows(named=True):
        raw_lbl = r[label_col]
        if raw_lbl is None:
            continue
        lbl = str(raw_lbl).strip()
        if not lbl:  # 忽略空标签（无工作地）
            continue
        y = extract_year_from_value(r[region_person_id_col])
        if y is None:
            continue
        years_by_label.setdefault(lbl, []).append(y)
        all_years.append(y)

    global_year: Optional[int] = None
    if all_years:
        c = Counter(all_years)
        global_year = c.most_common(1)[0][0]

    year_by_label: Dict[str, int] = {}
    for lbl, ys in years_by_label.items():
        c = Counter(ys)
        year_by_label[lbl] = c.most_common(1)[0][0]
    return year_by_label, global_year

def pick_dens_pop_for_year(libgeo: str, target_year: int, libgeo_density: Dict[str, List[Tuple[int, float]]]) -> Tuple[Optional[float], Optional[int]]:
    series = libgeo_density.get(libgeo)
    if not series:
        return None, None
    for y, d in series:
        if y == target_year:
            return d, y
    nearest = None
    best_diff = None
    for y, d in series:
        diff = abs(y - target_year)
        if best_diff is None or diff < best_diff or (diff == best_diff and y < nearest[0]):
            nearest = (y, d)
            best_diff = diff
    if nearest:
        return nearest[1], nearest[0]
    return None, None

def main():
    # 读取规则 & INSEE 历史密度
    rules_map = read_combined_rules_xlsx(RULES_XLSX_PATH)
    print(f"使用规则文件: {RULES_XLSX_PATH}")
    libgeo_density = read_insee_density_xlsx(RP_XLSX_PATH)

    # 从 RP 历史密度构建 libgeo 名称映射（优先匹配）
    rp_name_map = {normalize_name(lib): lib for lib in libgeo_density.keys()}
    # 新增：从上次输出的 missing_rules（若存在且已手工补充 libgeo）构建第三优先级映射
    missing_rules_map = read_missing_rules_xlsx(OUTPUT_XLSX)
    print(f"RP 名称库条目数: {len(rp_name_map)}；规则映射条目数: {len(rules_map)}；missing_rules 映射条目数: {len(missing_rules_map)}")

    # 读取 parquet
    if not os.path.exists(PARQUET_PATH):
        raise FileNotFoundError(f"未找到 parquet: {PARQUET_PATH}")
    df = pl.read_parquet(PARQUET_PATH)

    # 仅使用工作地标签；不回退到 home
    label_col = "person_work_insee_name"
    if label_col not in df.columns:
        raise ValueError(f"parquet 中未找到列 '{label_col}'，请检查。当前列有：{list(df.columns)}")

    # region_person_id（或年份列回退）
    region_person_id_col = "region_person_id" if "region_person_id" in df.columns else None
    if region_person_id_col is None:
        for cand in ["year", "annee", "an"]:
            if cand in df.columns:
                region_person_id_col = cand
                break
    if region_person_id_col is None:
        raise ValueError(f"parquet 中未找到 'region_person_id' 或年份列。当前列有：{list(df.columns)}")

    print(f"使用列: label_col='{label_col}', region_person_id_col='{region_person_id_col}'")

    # 推断每个标签使用的年份（众数），以及全局回退年份
    year_by_label, global_year = infer_year_per_label(df, label_col, region_person_id_col)

    # 仅收集存在工作地的唯一标签（过滤空/缺失）
    trimmed = pl.col(label_col).cast(pl.Utf8).str.replace(r"^\s+|\s+$", "", literal=False)
    labels = [
        r[0]
        for r in (
            df
            .select([trimmed.alias("__lbl")])
            .filter(pl.col("__lbl").is_not_null() & (pl.col("__lbl") != ""))
            .select(["__lbl"])
            .unique()
            .iter_rows()
        )
    ]
    labels.sort()

    rows = []
    missing_rules = 0
    missing_density = 0
    recovered_by_missing_rules = 0  # 新增统计
    for lbl in labels:
        ln = normalize_name(lbl)

        # 1) RP 名单直接匹配
        libgeo = rp_name_map.get(ln)
        source = "rp"

        # 2) 规则表回退
        if not libgeo:
            libgeo = rules_map.get(ln)
            source = "rules" if libgeo else None

        # 3) 最后一次：missing_rules sheet（用户手工补完）回补
        if not libgeo:
            libgeo = missing_rules_map.get(ln)
            if libgeo:
                source = "missing_rules"
                recovered_by_missing_rules += 1

        if not libgeo:
            missing_rules += 1
            rows.append({"person_work_insee": lbl, "libgeo": None, "an_used": None, "dens_pop": None})
            continue

        target_year = year_by_label.get(lbl, global_year)
        dens, used_year = (None, None)
        if target_year is not None:
            dens, used_year = pick_dens_pop_for_year(libgeo, target_year, libgeo_density)

        if dens is None:
            missing_density += 1

        rows.append({
            "person_work_insee": lbl,
            "libgeo": libgeo,
            "an_used": used_year,
            "dens_pop": dens,
            # "match_source": source,  # 如需审计来源可取消注释
        })

    out_df = pl.DataFrame(rows)

    # 统计与未匹配清单（按出现次数；使用正则裁剪首尾空格）
    labels_df = (
        df
        .select([trimmed.alias("__lbl")])
        .filter(pl.col("__lbl").is_not_null() & (pl.col("__lbl") != ""))
        .group_by("__lbl")
        .agg(pl.len().alias("n"))
        .sort(by="n", descending=True)
    )
    counts_df = labels_df.to_pandas().rename(columns={"__lbl": "person_work_insee"})

    # 修复：当无未匹配标签时，构造带列的空 DataFrame，避免 KeyError
    import pandas as pd
    missing_rows = [r for r in rows if r["libgeo"] is None]
    if missing_rows:
        missing_df = (
            pl.DataFrame(missing_rows)
            .to_pandas()
            .merge(counts_df, on="person_work_insee", how="left")
            .sort_values(by=["n", "person_work_insee"], ascending=[False, True])
        )
    else:
        # 带上预期列，含统计列 n，以保证后续写入和排序健壮
        missing_df = pd.DataFrame(columns=["person_work_insee", "libgeo", "an_used", "dens_pop", "n"])

    stats_df = pl.DataFrame([{
        "total_labels": len(rows),
        "unmapped_labels": missing_rules,
        "mapped_labels": len(rows) - missing_rules,
        "coverage_ratio": (len(rows) - missing_rules) / len(rows) if rows else 0.0,
        "no_density": missing_density,
        "recovered_by_missing_rules": recovered_by_missing_rules,
    }]).to_pandas()

    # 生成输出
    import pandas as pd
    os.makedirs(os.path.dirname(OUTPUT_XLSX), exist_ok=True)
    try:
        with pd.ExcelWriter(OUTPUT_XLSX, engine="openpyxl") as writer:
            out_df.to_pandas().to_excel(writer, index=False, sheet_name="person_work_insee_dens_pop")
            missing_df.to_excel(writer, index=False, sheet_name="missing_rules")
            stats_df.to_excel(writer, index=False, sheet_name="stats")
        print("✅ 已生成 person_work_insee 与 dens_pop 对应 xlsx（含 missing_rules 与 stats）")
        print(f"   输出: {OUTPUT_XLSX}")
    except Exception as e:
        print(f"⚠️ 写 xlsx 失败（可能缺少 openpyxl），回退写 CSV: {e}")
        fallback_csv = OUTPUT_XLSX.replace(".xlsx", ".csv")
        out_df.write_csv(fallback_csv)
        missing_csv = "/Users/fengzhonghui/Desktop/MOBIS/1002/insee_mappings/work/unmapped_work_labels.csv"
        os.makedirs(os.path.dirname(missing_csv), exist_ok=True)
        missing_df.to_csv(missing_csv, index=False)
        print(f"✅ 已生成 CSV: {fallback_csv}")
        print(f"✅ 已生成未匹配清单 CSV: {missing_csv}")

    total = len(rows)
    print(f"汇总: 总标签 {total}, 无规则 {missing_rules}, 无密度 {missing_density}，missing_rules 回补 {recovered_by_missing_rules}")

if __name__ == "__main__":
    main()