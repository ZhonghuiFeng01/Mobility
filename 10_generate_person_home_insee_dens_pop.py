import os
import re
import unicodedata
from collections import Counter
from typing import Dict, List, Optional, Tuple

import polars as pl


PARQUET_PATH = "/Users/fengzhonghui/Desktop/MOBIS/1002/all.household.trips.with_persons.with_tuu_home.parquet"
RULES_XLSX_PATH = "/Users/fengzhonghui/Desktop/MOBIS/1002/insee_mappings/home_label_libgeo_rules_combined.xlsx"
RP_XLSX_PATH = "/Users/fengzhonghui/Desktop/MOBIS/Zahavi_script/insee_rp_hist_1968.xlsx"
OUTPUT_XLSX = "/Users/fengzhonghui/Desktop/MOBIS/1002/insee_mappings/person_home_insee_dens_pop.xlsx"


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


def read_combined_rules_xlsx(path: str) -> Dict[str, str]:
    import pandas as pd
    if not os.path.exists(path):
        raise FileNotFoundError(f"未找到两列规则 xlsx: {path}")
    df = pd.read_excel(path, engine="openpyxl")
    cols = {c.strip(): c for c in df.columns}
    label_col_key = None
    for cand in ["person_home_insee_name", "label"]:
        if cand in cols:
            label_col_key = cand
            break
    if label_col_key is None or "libgeo" not in cols:
        raise ValueError("规则文件需包含 'person_home_insee_name' 或 'label'，以及 'libgeo' 两列")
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

    # 读取所有工作表，且不指定表头；后续自动识别表头行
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

        # 在前 50 行中尝试定位表头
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
            # 此工作表不是我们要的，继续下一个
            continue

        # 确认关键列的索引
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

        # 若关键列没有全部识别，跳过此工作表
        if None in col_idx.values():
            continue

        # 提取数据区（表头行之后）
        data_rows = raw.iloc[header_row_idx + 1:].reset_index(drop=True)
        lib_series = data_rows.iloc[:, col_idx["libgeo"]]
        year_series = data_rows.iloc[:, col_idx["an"]]
        dens_series = data_rows.iloc[:, col_idx["dens_pop"]]

        # 逐行构建映射
        for j in range(len(data_rows)):
            lib = lib_series.iloc[j]
            y = year_series.iloc[j]
            d = dens_series.iloc[j]
            if pd.isna(lib) or pd.isna(y) or pd.isna(d):
                continue

            lib_str = str(lib).strip()

            # 解析年份
            try:
                year_int = int(str(y).strip().split(".")[0])
            except Exception:
                # 可能是字符串年份或带空格
                try:
                    year_int = int(re.sub(r"[^0-9]", "", str(y)))
                except Exception:
                    continue

            # 解析密度（支持法式逗号小数）
            s = str(d).replace("\xa0", "").replace(" ", "").replace(",", ".")
            try:
                dens_f = float(s)
            except Exception:
                continue

            libgeo_map.setdefault(lib_str, []).append((year_int, dens_f))

        found_any = True

    if not found_any:
        raise ValueError("未能在 INSEE 文件中自动识别包含 'libgeo'/'an'/'dens_pop' 的表/表头，请检查文件结构或提供具体表名。")

    # 对每个 libgeo 的序列按年份排序
    for lib in list(libgeo_map.keys()):
        series = libgeo_map[lib]
        # 去重（同年多值保留最后一个），再排序
        tmp = {}
        for y, d in series:
            tmp[y] = d
        libgeo_map[lib] = sorted(((y, d) for y, d in tmp.items()), key=lambda x: x[0])

    return libgeo_map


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
    # 为每个 person_home_insee 选出现次数最多的年份
    years_by_label: Dict[str, List[int]] = {}
    all_years: List[int] = []
    for r in df_parquet.select([label_col, region_person_id_col]).iter_rows(named=True):
        lbl = r[label_col]
        rid = r[region_person_id_col]
        if lbl is None:
            continue
        y = extract_year_from_value(rid)
        if y is None:
            continue
        years_by_label.setdefault(lbl, []).append(y)
        all_years.append(y)
    # 计算众数年份（全局回退）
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
    # 精确命中
    for y, d in series:
        if y == target_year:
            return d, y
    # 选择最接近年份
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


# 辅助：猜测标签列（家庭住址+INSEE名称）
def guess_label_col(df: pl.DataFrame) -> str:
    def norm_col(s: str) -> list[str]:
        s = s.strip().lower()
        s = unicodedata.normalize("NFKD", s)
        s = "".join(c for c in s if not unicodedata.combining(c))
        s = re.sub(r"[^a-z0-9]+", " ", s)
        return [t for t in s.split() if t]

    home_syns = {"home", "dom", "domicile", "residence", "resid", "household", "tuu", "menage"}
    insee_syns = {"insee", "libgeo", "libelle", "libellegeo", "libellegeographique", "geo", "commune", "ville"}
    name_syns = {"label", "name", "nom", "lib", "libell", "libelle"}

    best_col = None
    best_score = -1

    for col in df.columns:
        toks = set(norm_col(col))
        has_home = any(t in toks for t in home_syns)
        has_insee = any(t in toks for t in insee_syns)
        has_name = any(t in toks for t in name_syns)
        # 至少需要包含 home + (insee 或 name)
        if not has_home or not (has_insee or has_name):
            continue
        score = (2 if has_home else 0) + (2 if has_insee else 0) + (1 if has_name else 0)
        if score > best_score:
            best_score = score
            best_col = col

    return best_col

# 辅助：猜测 region_person_id 列（或年份列回退）
def guess_region_person_id_col(df: pl.DataFrame) -> str:
    def norm_col(s: str) -> list[str]:
        s = s.strip().lower()
        s = unicodedata.normalize("NFKD", s)
        s = "".join(c for c in s if not unicodedata.combining(c))
        s = re.sub(r"[^a-z0-9]+", " ", s)
        return [t for t in s.split() if t]

    region_syns = {"region", "reg"}
    person_syns = {"person", "pers", "individual", "individu"}
    id_syns = {"id", "identifiant", "identifier"}
    year_syns = {"year", "annee", "an"}

    # 首选包含 region+person+id 的列
    best_col = None
    for col in df.columns:
        toks = set(norm_col(col))
        has_region = any(t in toks for t in region_syns)
        has_person = any(t in toks for t in person_syns)
        has_id = any(t in toks for t in id_syns)
        if has_region and has_person and has_id:
            best_col = col
            break
    if best_col:
        return best_col

    # 回退到年份列（若存在则直接用年份值）
    for col in df.columns:
        toks = set(norm_col(col))
        if any(t in toks for t in year_syns):
            return col

    return None


def main():
    # 读取两列规则
    rules_map = read_combined_rules_xlsx(RULES_XLSX_PATH)
    # 读取 INSEE 历史密度
    libgeo_density = read_insee_density_xlsx(RP_XLSX_PATH)

    # 读取 parquet
    if not os.path.exists(PARQUET_PATH):
        raise FileNotFoundError(f"未找到 parquet: {PARQUET_PATH}")
    df = pl.read_parquet(PARQUET_PATH)

    # 寻找标签列（先候选，再启发式）
    label_col_candidates = [
        "person_home_insee",
        "person_home_insee_name",
        "label",
        "home_insee_name",
        "home_insee",
        "home_label",
    ]
    label_col = next((c for c in label_col_candidates if c in df.columns), None)
    if label_col is None:
        label_col = guess_label_col(df)
    if label_col is None:
        raise ValueError(f"parquet 中未找到标签列。请检查列名，当前列有：{list(df.columns)}")

    # 寻找 region_person_id（或年份列回退）
    region_person_id_col = "region_person_id" if "region_person_id" in df.columns else guess_region_person_id_col(df)
    if region_person_id_col is None:
        raise ValueError(f"parquet 中未找到 'region_person_id' 或年份列。当前列有：{list(df.columns)}")

    print(f"使用列: label_col='{label_col}', region_person_id_col='{region_person_id_col}'")

    # 推断每个标签使用的年份（众数），以及全局回退年份
    year_by_label, global_year = infer_year_per_label(df, label_col, region_person_id_col)

    # 准备唯一标签列表
    labels = [r[0] for r in df.select([label_col]).unique().iter_rows() if r[0] is not None]
    labels.sort()

    # 生成映射结果
    rows = []
    missing_rules = 0
    missing_density = 0
    for lbl in labels:
        ln = normalize_name(lbl)
        libgeo = rules_map.get(ln)
        if not libgeo:
            missing_rules += 1
            rows.append({"person_home_insee": lbl, "libgeo": None, "an_used": None, "dens_pop": None})
            continue
        # 标签年份
        target_year = year_by_label.get(lbl, global_year)
        dens, used_year = (None, None)
        if target_year is not None:
            dens, used_year = pick_dens_pop_for_year(libgeo, target_year, libgeo_density)
        else:
            dens, used_year = (None, None)
        if dens is None:
            missing_density += 1
        rows.append({
            "person_home_insee": lbl,
            "libgeo": libgeo,
            "an_used": used_year,
            "dens_pop": dens,
        })

    out_df = pl.DataFrame(rows)

    # 写出结果 xlsx（若 openpyxl 缺失则写 CSV）
    import pandas as pd
    os.makedirs(os.path.dirname(OUTPUT_XLSX), exist_ok=True)
    try:
        with pd.ExcelWriter(OUTPUT_XLSX, engine="openpyxl") as writer:
            out_df.to_pandas().to_excel(writer, index=False, sheet_name="person_home_insee_dens_pop")
        print("✅ 已生成 person_home_insee 与 dens_pop 对应 xlsx")
        print(f"   输出: {OUTPUT_XLSX}")
    except Exception as e:
        print(f"⚠️ 写 xlsx 失败（可能缺少 openpyxl），回退写 CSV: {e}")
        fallback_csv = OUTPUT_XLSX.replace(".xlsx", ".csv")
        out_df.write_csv(fallback_csv)
        print(f"✅ 已生成 CSV: {fallback_csv}")

    total = len(rows)
    print(f"汇总: 总标签 {total}, 无规则 {missing_rules}, 无密度 {missing_density}")


if __name__ == "__main__":
    main()