import os
import sys
import pandas as pd
from pathlib import Path
import polars as pl
import argparse
import matplotlib.pyplot as plt

BASE_DIR = "/Users/fengzhonghui/Desktop/NewStd"
OUTPUT_DIR = "/Users/fengzhonghui/Desktop/MOBIS/1002/1029"
AGG_CSV = Path(OUTPUT_DIR) / "reference_household_age_cross_counts.csv"
BY_CITY_CSV = Path(OUTPUT_DIR) / "reference_household_age_cross_counts_by_city.csv"
AGG_XLSX = Path(OUTPUT_DIR) / "reference_household_age_cross_counts.xlsx"
BY_CITY_XLSX = Path(OUTPUT_DIR) / "reference_household_age_cross_counts_by_city.xlsx"

# module constants (age split at 18)
CHILD_SPLIT_AGE = 18

# 模块常量（列类别，Household 类型细分）
ROW_CATS = [
    "Reference person",
    "Spouse",
    "Child>18",
    "Child<=18",
    "Roommate or tenant",
    "Other relative",
    "Other non relative",
    "Unknown",
]
# 常量：列类别（Household 类型细分）
COL_CATS = [
    "Single:man",
    "Single: woman",
    "Couple:no child",
    "Couple:child<=18 only",
    "Couple:child>18 only",
    "Couple:mixed children",
    "Singleparent: father",
    "Singleparent: mother",
    "Other",          # 修正大小写，保持与映射一致
    "Unknown",        # 新增：包含未知类别（编码值=0）
]

# household_type mapping: numeric or string -> label
HOUSEHOLD_MAP_NUM = {
    0: "Unknown",              # 新增：未知/缺失编码
    1: "Single:man",
    2: "Single:woman",
    3: "Couple:no child",
    4: "Couple:children",
    5: "Singleparent: father",
    6: "Singleparent: mother",
    7: "Other",
}
HOUSEHOLD_MAP_STR = {
    "single:man": "Single:man",
    "single:woman": "Single:woman",
    "couple:no_child": "Couple:no child",
    "couple:children": "Couple:children",
    "singleparent:father": "Singleparent: father",
    "singleparent:mother": "Singleparent: mother",
    "other": "Other",
}

# reference_person_link mapping (numeric or string)
REF_LINK_NUM = {
    0: "Unknown",              # 新增：未知/缺失编码
    1: "Reference person",
    2: "Spouse",
    3: "child",  # will be split by age
    4: "Roommate or tenant",
    5: "Other relative",
    6: "Other non relative",
}
REF_LINK_STR = {
    "reference_person": "Reference person",
    "spouse": "Spouse",
    "child": "child",  # will be split by age
    "roommate_or_tenant": "Roommate or tenant",
    "other:relative": "Other relative",
    "other:non_relative": "Other non relative",
}

def robust_read_dataframe(file_path: Path) -> pd.DataFrame | None:
    try:
        if file_path.suffix.lower() == ".parquet":
            try:
                return pd.read_parquet(file_path)
            except Exception as e:
                print(f"⚠️ 读取失败: {file_path} -> {e}")
                # 回退：使用 Polars 读取并解码，再转 pandas
                try:
                    df_pl = pl.read_parquet(file_path)
                    cols_to_utf8 = [
                        c for c in df_pl.columns
                        if df_pl[c].dtype in (pl.Categorical, pl.Enum, pl.Utf8)
                    ]
                    if cols_to_utf8:
                        df_pl = df_pl.with_columns([pl.col(c).cast(pl.Utf8) for c in cols_to_utf8])
                    return df_pl.to_pandas()
                except Exception as e2:
                    print(f"⚠️ Polars 回退也失败: {file_path} -> {e2}")
                    return None
        elif file_path.suffix.lower() == ".csv":
            try:
                return pd.read_csv(file_path)
            except UnicodeDecodeError:
                for enc in ["utf-8", "latin-1", "cp1252"]:
                    try:
                        return pd.read_csv(file_path, encoding=enc)
                    except UnicodeDecodeError:
                        continue
                raise
        else:
            return None
    except Exception as e:
        print(f"⚠️ 未知读取错误: {file_path} -> {e}")
        return None

def find_persons_file(city_dir: Path) -> Path | None:
    # Prefer persons.parquet, fallback to persons.csv
    for name in ["persons.parquet", "persons.csv"]:
        p = city_dir / name
        if p.exists():
            return p
    # Some datasets may use alternative names
    for alt in ["person.parquet", "individuals.parquet", "person.csv", "individuals.csv"]:
        p = city_dir / alt
        if p.exists():
            return p
    return None

def standardize_columns(df: pd.DataFrame) -> pd.DataFrame:
    # reference_person_link
    ref_candidates = [
        "reference_person_link",
        "person_reference_person_link",
        "reference_person_link_code",
        "person_reference_person_link_code",
    ]
    ref_col = next((c for c in ref_candidates if c in df.columns), None)

    # household_type
    hh_candidates = ["household_type", "household_type_code"]
    hh_col = next((c for c in hh_candidates if c in df.columns), None)

    # age
    age_candidates = ["age", "person_age", "age_years"]
    age_col = next((c for c in age_candidates if c in df.columns), None)

    missing = [name for name, col in [("reference_person_link", ref_col), ("household_type", hh_col), ("age", age_col)] if col is None]
    if missing:
        raise KeyError(f"缺少列: {', '.join(missing)}")

    # Keep only necessary columns and rename
    df_small = df[[ref_col, hh_col, age_col]].copy()
    df_small.rename(columns={ref_col: "reference_person_link", hh_col: "household_type", age_col: "age"}, inplace=True)
    return df_small

def normalize_household_type(val) -> str | None:
    if pd.isna(val):
        return "Unknown"
    try:
        num = int(val)
        # 数值编码直接映射，含0->Unknown
        return HOUSEHOLD_MAP_NUM.get(num, "Unknown")
    except Exception:
        s = str(val).strip().lower()
        # 未识别的字符串也归入 Unknown（原为 Other）
        return HOUSEHOLD_MAP_STR.get(s, "Unknown")

def normalize_ref_link(val) -> str | None:
    if pd.isna(val):
        return "Unknown"
    try:
        num = int(val)
        # 数值编码直接映射，含0->Unknown
        return REF_LINK_NUM.get(num, "Unknown")
    except Exception:
        s = str(val).strip().lower()
        return REF_LINK_STR.get(s, "Unknown")

def compute_row_category(ref_link_label: str | None, age_val) -> str | None:
    if ref_link_label is None or ref_link_label == "Unknown":
        return "Unknown"
    if ref_link_label == "child":
        try:
            age_num = float(age_val)
        except Exception:
            return "Unknown"
        if pd.isna(age_val) or pd.isna(age_num):
            return "Unknown"
        if age_num > CHILD_SPLIT_AGE:
            return f"Child>{CHILD_SPLIT_AGE}"
        else:
            return f"Child<={CHILD_SPLIT_AGE}"
    else:
        return ref_link_label

def refine_household_label(base_label: str, child_profile: str | None) -> str:
    # base_label ∈ {"Single:man","Single:woman","Couple:no child","Couple:children",
    #               "Singleparent: father","Singleparent: mother","Other"}
    if child_profile is None:
        return base_label

    if base_label == "Couple:children":
        if child_profile == "child<=18 only":
            return "Couple:child<=18 only"
        if child_profile == "child>18 only":
            return "Couple:child>18 only"
        if child_profile == "children mixed":
            return "Couple:mixed children"
        # 无子女信息时退回基础类别
        return base_label

    if base_label == "Singleparent: father":
        if child_profile == "child<=18 only":
            return "Singleparent: father: child<=18 only"
        if child_profile == "child>18 only":
            return "Singleparent: father: child>18 only"
        if child_profile == "children mixed":
            return "Singleparent: father: children mixed"
        return base_label

    if base_label == "Singleparent: mother":
        if child_profile == "child<=18 only":
            return "Singleparent: mother: child<=18 only"
        if child_profile == "child>18 only":
            return "Singleparent: mother: child>18 only"
        if child_profile == "children mixed":
            return "Singleparent: mother: children mixed"
        return base_label

    # Single 与 Other 不细化
    return base_label

def refine_other_label(base_label: str, child_profile: str | None, has_reference: bool, has_spouse: bool, has_roommate: bool, has_other_nonchild: bool, n_reference: int | None) -> str:
    if base_label != "Other":
        return base_label

    # 取消“PR>1”专门类别；不再输出该标签
    # n_reference 保留以备后续需要，但这里不做分类

    has_nonchild = bool(has_roommate) or bool(has_other_nonchild)
    has_child_any = (child_profile is not None) and (child_profile != "no_child")

    # PR only（只有参考人员，无配偶、无子女、无其他成员）
    if has_reference and (not has_spouse) and (not has_child_any) and (not has_nonchild):
        return "Other:PR"

    # 新：PR + Spouse + Children（无 someone else）重定向到 Couple:children 细分
    if has_reference and has_spouse and has_child_any and (not has_nonchild):
        if child_profile == "child<=18 only":
            return "Couple:child<=18 only"
        if child_profile == "child>18 only":
            return "Couple:child>18 only"
        if child_profile == "children mixed":
            return "Couple:mixed children"
        return "Couple:children"

    # PR + Spouse + Children + someone else（三类，保留为Other并输出）
    if has_reference and has_spouse and has_child_any and has_nonchild:
        if child_profile == "child<=18 only":
            return "Other: PR+Spouse+ Children<=18 only + someone else"
        if child_profile == "child>18 only":
            return "Other: PR+spouse +children>18 only + someone else"
        if child_profile == "children mixed":
            return "Other: PR+spouse +children mixed + someone else"
        return "Other"

    # PR + Spouse + someone not children（无子女，且存在至少一个非子女成员）
    if has_reference and has_spouse and (not has_child_any) and has_nonchild:
        return "Other: PR+Spouse+ someone not children"

    # PR + children only（无配偶、无其他非子女成员）
    if has_reference and (not has_spouse) and has_child_any and (not has_nonchild):
        if child_profile == "child<=18 only":
            return "Other: PR+ child<=18 only"
        if child_profile == "child>18 only":
            return "Other: PR+ child>18 only"
        if child_profile == "children mixed":
            return "Other: PR+children mixed"
        return "Other"

    # PR + children + someone not spouse（无配偶，但有子女，且存在至少一个非子女成员）
    if has_reference and (not has_spouse) and has_child_any and has_nonchild:
        if child_profile == "child<=18 only":
            return "Other: PR+children<=18 only + someone not spouse"
        if child_profile == "child>18 only":
            return "Other: PR+children>18 only + someone not spouse"
        if child_profile == "children mixed":
            return "Other: PR+children mixed + someone not spouse"
        return "Other"

    # PR + someone not children or spouse（无子女、无配偶，但存在非子女成员）
    if has_reference and (not has_spouse) and (not has_child_any) and has_nonchild:
        return "Other: PR+someone not children or spouse"

    # 其它情况归为 Other
    return "Other"

def aggregate_counts(df: pd.DataFrame, city_name: str, agg_df: pd.DataFrame, by_city_rows: list[dict]):
    # Normalize columns
    df = df.copy()
    df["household_label"] = df["household_type"].map(normalize_household_type)
    df["ref_link_label_raw"] = df["reference_person_link"].map(normalize_ref_link)
    df["row_label"] = [compute_row_category(r, a) for r, a in zip(df["ref_link_label_raw"], df["age"])]

    # 将不在预设集合中的标签，统一回退到 Unknown（不再过滤任何个体）
    df["row_label"] = df["row_label"].where(df["row_label"].isin(ROW_CATS), "Unknown")
    df["household_label"] = df["household_label"].where(df["household_label"].isin(COL_CATS), "Unknown")

    # Count
    counts = df.groupby(["row_label", "household_label"]).size().reset_index(name="count")

    # Update aggregate
    for _, row in counts.iterrows():
        r = row["row_label"]
        c = row["household_label"]
        agg_df.loc[r, c] += int(row["count"])

    # Save per-city breakdown
    for _, row in counts.iterrows():
        by_city_rows.append({
            "city": city_name,
            "row_label": row["row_label"],
            "household_label": row["household_label"],
            "count": int(row["count"]),
        })

def render_from_agg_parquet(agg_parquet_path: Path, out_png: Path, out_xlsx: Path):
    # 使用 ExcelWriter 将三种阈值分别写入 Sheet1/Sheet2/Sheet3
    # ... existing code ...
    # Pre-check: print total number of input rows
    df_preview = robust_read_dataframe(agg_parquet_path)
    if df_preview is not None:
        try:
            n_rows = int(df_preview.shape[0])
        except Exception:
            n_rows = len(df_preview)
        print(f"Total input rows: {n_rows}")
    else:
        print("⚠️ Unable to preview input rows (read failed).")

    # Ensure output directories exist before writing files
    from pathlib import Path
    Path(out_xlsx).parent.mkdir(parents=True, exist_ok=True)
    Path(out_png).parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(out_xlsx) as writer:
        # Sheet1：18岁
        pivot18, title18 = build_pivot_with_age_split(agg_parquet_path, 18)
        if pivot18 is not None:
            pivot18.to_excel(writer, sheet_name="Sheet1")
            print("✅ 写入 Sheet1（18岁分界）完成。")

        # Sheet2：20岁
        pivot20, title20 = build_pivot_with_age_split(agg_parquet_path, 20)
        if pivot20 is not None:
            pivot20.to_excel(writer, sheet_name="Sheet2")
            print("✅ 写入 Sheet2（20岁分界）完成。")

        # Sheet3：25岁
        pivot25, title25 = build_pivot_with_age_split(agg_parquet_path, 25)
        if pivot25 is not None:
            pivot25.to_excel(writer, sheet_name="Sheet3")
            print("✅ 写入 Sheet3（25岁分界）完成。")

    # 可选：生成一张PNG用于预览（默认用18岁）
    if pivot18 is not None:
        save_table_image(pivot18, title18, out_png)

    print(f"✅ 交叉表输出完成：Excel -> {out_xlsx}；PNG（18岁）-> {out_png}")
    return


def build_pivot_with_age_split(agg_parquet_path: Path | str, split_age: int):
    # 使用指定阈值构建交叉表（返回 pivot 和标题），不直接写文件
    df = robust_read_dataframe(Path(agg_parquet_path))
    if df is None or df.empty:
        print(f"❌ 无法读取或数据为空: {agg_parquet_path}")
        return None, None

    def pick_col(candidates: list[str]) -> str | None:
        for c in candidates:
            if c in df.columns:
                return c
        return None

    ref_col = pick_col([
        "reference_person_link",
        "person_reference_person_link",
        "person_ref_person_link",
        "ref_person_link",
    ])
    age_col = pick_col(["age", "person_age", "person_age_years", "age_years"])
    hh_col = pick_col([
        "household_type",
        "household_type_std",
        "household_category",
        "household_composition",
    ])
    hh_id_col = pick_col([
        "household_id",
        "household_uid",
        "household_key",
        "household_code",
        "household_number",
        "person_household_id",
        "hhid",
        "household",
    ])
    # 新增：region_hh_id（survey_year 和 household_id 组合）
    region_hh_id_col = pick_col(["region_hh_id"])
    region_col = pick_col([
        "region", "survey_region", "region_code", "region_name",
        "city", "city_name", "dataset_region", "dataset_city"
    ])
    rpid_col = "region_person_id" if "region_person_id" in df.columns else None

    # 现在强制要求存在 region_hh_id
    missing = [name for name, col in [
        ("reference_person_link", ref_col),
        ("age", age_col),
        ("household_type", hh_col),
        ("region_hh_id", region_hh_id_col),
    ] if col is None]
    if missing:
        print(f"❌ 缺少必要列: {', '.join(missing)}。该脚本要求使用 region_hh_id 作为唯一的家庭聚合键。")
        return None, None

    def normalize_ref(v):
        if pd.isna(v):
            return "Unknown"
        if isinstance(v, (int, float)):
            v = int(v)
            mapping = {
                0: "Unknown",
                1: "Reference person",
                2: "Spouse",
                3: "child",
                4: "Roommate or tenant",
                5: "Other relative",
                6: "Other non relative",
            }
            return mapping.get(v, "Unknown")
        s = str(v).strip().lower()
        mapping_str = {
            "reference_person": "Reference person",
            "spouse": "Spouse",
            "child": "child",
            "roommate_or_tenant": "Roommate or tenant",
            "other:relative": "Other relative",
            "other:non_relative": "Other non relative",
        }
        return mapping_str.get(s, "Unknown")

    # 标准化关系与年龄
    df["_ref_norm"] = df[ref_col].map(normalize_ref)
    df["_age_num"] = pd.to_numeric(df[age_col], errors="coerce").fillna(-1)

    # 角色标志（按 split_age）
    df["_is_child"] = df["_ref_norm"].eq("child")
    # 修补：孩子年龄必须已知（>=0）才计入分界判断
    df["_is_child_le"] = df["_is_child"] & (df["_age_num"] >= 0) & (df["_age_num"] <= split_age)
    df["_is_child_gt"] = df["_is_child"] & (df["_age_num"] > split_age)
    df["_is_reference"] = df["_ref_norm"].eq("Reference person")
    df["_is_spouse"] = df["_ref_norm"].eq("Spouse")
    df["_is_roommate"] = df["_ref_norm"].eq("Roommate or tenant")
    df["_is_other_nonchild"] = df["_ref_norm"].isin(["Other relative", "Other non relative"])

    # household 基础类别
    df["_household_base"] = df[hh_col].map(normalize_household_type)

    # 家庭聚合键（只保留 region_hh_id 一种）
    df["_hh_group_key"] = df[region_hh_id_col].astype(str)

    # 按家庭键聚合角色标志并判定 child_profile
    hh_flags = df.groupby("_hh_group_key").agg(
        has_child_le=("_is_child_le", "any"),
        has_child_gt=("_is_child_gt", "any"),
        has_reference=("_is_reference", "any"),
        has_spouse=("_is_spouse", "any"),
        has_roommate=("_is_roommate", "any"),
        has_other_nonchild=("_is_other_nonchild", "any"),
        n_reference=("_is_reference", "sum"),
    )

    def child_profile_fn(row):
        le, gt = bool(row["has_child_le"]), bool(row["has_child_gt"])
        if not le and not gt:
            return "no_child"
        if le and gt:
            return "children mixed"
        if le:
            return f"child<={split_age} only"
        return f"child>{split_age} only"

    hh_flags["child_profile"] = hh_flags.apply(child_profile_fn, axis=1)

    df = df.merge(
        hh_flags[["child_profile", "has_reference", "has_spouse", "has_roommate", "has_other_nonchild", "n_reference"]],
        left_on="_hh_group_key", right_index=True, how="left"
    )

    # 缺省与类型安全
    if "child_profile" not in df.columns:
        df["child_profile"] = "no_child"
    else:
        df["child_profile"] = df["child_profile"].fillna("no_child")
    for col in ["has_reference", "has_spouse", "has_roommate", "has_other_nonchild"]:
        if col not in df.columns:
            df[col] = False
        else:
            df[col] = df[col].fillna(False)
    if "n_reference" not in df.columns:
        df["n_reference"] = 0
    else:
        df["n_reference"] = df["n_reference"].fillna(0).astype(int)

    # household 标签细化（动态阈值）
    def refine_household_label_dyn(base_label: str, child_profile: str | None) -> str:
        if child_profile is None or child_profile == "no_child":
            return base_label
        if base_label == "Couple:children":
            if child_profile.startswith("child<="):
                return f"Couple:child<={split_age} only"
            if child_profile.startswith("child>"):
                return f"Couple:child>{split_age} only"
            if child_profile == "children mixed":
                return "Couple:mixed children"
            return base_label
        if base_label == "Singleparent: father":
            if child_profile.startswith("child<="):
                return f"Singleparent: father: child<={split_age} only"
            if child_profile.startswith("child>"):
                return f"Singleparent: father: child>{split_age} only"
            if child_profile == "children mixed":
                return "Singleparent: father: children mixed"
            return base_label
        if base_label == "Singleparent: mother":
            if child_profile.startswith("child<="):
                return f"Singleparent: mother: child<={split_age} only"
            if child_profile.startswith("child>"):
                return f"Singleparent: mother: child>{split_age} only"
            if child_profile == "children mixed":
                return "Singleparent: mother: children mixed"
            return base_label
        # Single 与纯 Other 不细化
        return base_label

    def refine_other_label_dyn(base_label: str, child_profile: str | None, has_reference: bool, has_spouse: bool, has_roommate: bool, has_other_nonchild: bool, n_reference: int | None) -> str:
        if base_label != "Other":
            return base_label
        has_nonchild = bool(has_roommate) or bool(has_other_nonchild)
        has_child_any = (child_profile is not None) and (child_profile != "no_child")
        if has_reference and (not has_spouse) and (not has_child_any) and (not has_nonchild):
            return "Other:PR"
        if has_reference and has_spouse and has_child_any and (not has_nonchild):
            return refine_household_label_dyn("Couple:children", child_profile)
        if has_reference and has_spouse and has_child_any and has_nonchild:
            if child_profile.startswith("child<="):
                return f"Other: PR+Spouse+ Children<={split_age} only + someone else"
            if child_profile.startswith("child>"):
                return f"Other: PR+spouse +children>{split_age} only + someone else"
            if child_profile == "children mixed":
                return "Other: PR+spouse +children mixed + someone else"
            return "Other"
        if has_reference and has_spouse and (not has_child_any) and has_nonchild:
            return "Other: PR+Spouse+ someone not children"
        if has_reference and (not has_spouse) and has_child_any and (not has_nonchild):
            if child_profile.startswith("child<="):
                return f"Other: PR+ child<={split_age} only"
            if child_profile.startswith("child>"):
                return f"Other: PR+ child>{split_age} only"
            if child_profile == "children mixed":
                return "Other: PR+children mixed"
            return "Other"
        if has_reference and (not has_spouse) and has_child_any and has_nonchild:
            if child_profile.startswith("child<="):
                return f"Other: PR+children<={split_age} only + someone not spouse"
            if child_profile.startswith("child>"):
                return f"Other: PR+children>{split_age} only + someone not spouse"
            if child_profile == "children mixed":
                return "Other: PR+children mixed + someone not spouse"
            return "Other"
        if has_reference and (not has_spouse) and (not has_child_any) and has_nonchild:
            return "Other: PR+someone not children or spouse"
        return "Other"

    df["_household_label"] = [refine_household_label_dyn(b, p) for b, p in zip(df["_household_base"], df["child_profile"])]

    def refine_other_label_dyn(base_label: str, child_profile: str | None, has_reference: bool, has_spouse: bool, has_roommate: bool, has_other_nonchild: bool) -> str:
        if base_label != "Other":
            return base_label
        has_nonchild = bool(has_roommate) or bool(has_other_nonchild)
        has_child_any = (child_profile is not None) and (child_profile != "no_child")
        if has_reference and (not has_spouse) and (not has_child_any) and (not has_nonchild):
            return "Other:PR"
        if has_reference and has_spouse and has_child_any and (not has_nonchild):
            return refine_household_label_dyn("Couple:children", child_profile)
        if has_reference and has_spouse and has_child_any and has_nonchild:
            if child_profile.startswith("child<="):
                return f"Other: PR+Spouse+ Children<={split_age} only + someone else"
            if child_profile.startswith("child>"):
                return f"Other: PR+spouse +children>{split_age} only + someone else"
            if child_profile == "children mixed":
                return "Other: PR+spouse +children mixed + someone else"
            return "Other"
        if has_reference and has_spouse and (not has_child_any) and has_nonchild:
            return "Other: PR+Spouse+ someone not children"
        if has_reference and (not has_spouse) and has_child_any and (not has_nonchild):
            if child_profile.startswith("child<="):
                return f"Other: PR+ child<={split_age} only"
            if child_profile.startswith("child>"):
                return f"Other: PR+ child>{split_age} only"
            if child_profile == "children mixed":
                return "Other: PR+children mixed"
            return "Other"
        if has_reference and (not has_spouse) and has_child_any and has_nonchild:
            if child_profile.startswith("child<="):
                return f"Other: PR+children<={split_age} only + someone not spouse"
            if child_profile.startswith("child>"):
                return f"Other: PR+children>{split_age} only + someone not spouse"
            if child_profile == "children mixed":
                return "Other: PR+children mixed + someone not spouse"
            return "Other"
        if has_reference and (not has_spouse) and (not has_child_any) and has_nonchild:
            return "Other: PR+someone not children or spouse"
        return "Other"

    df["_household_label"] = df.apply(
        lambda r: refine_other_label_dyn(
            r["_household_label"],
            r["child_profile"],
            bool(r["has_reference"]),
            bool(r["has_spouse"]),
            bool(r["has_roommate"]),
            bool(r["has_other_nonchild"]),
        ),
        axis=1
    )

    # 强制将不在预设集合中的 household 标签回退到 Unknown，避免 reindex 丢失
    allowed_rows = [
        "Single:man",
        "Single:woman",
        "Couple:no child",
        f"Couple:child<={split_age} only",
        f"Couple:child>{split_age} only",
        "Couple:mixed children",
        f"Singleparent: father: child<={split_age} only",
        f"Singleparent: father: child>{split_age} only",
        "Singleparent: father: children mixed",
        f"Singleparent: mother: child<={split_age} only",
        f"Singleparent: mother: child>{split_age} only",
        "Singleparent: mother: children mixed",
        "Other:PR",
        f"Other: PR+Spouse+ Children<={split_age} only + someone else",
        f"Other: PR+spouse +children>{split_age} only + someone else",
        "Other: PR+spouse +children mixed + someone else",
        "Other: PR+Spouse+ someone not children",
        f"Other: PR+ child<={split_age} only",
        f"Other: PR+ child>{split_age} only",
        "Other: PR+children mixed",
        f"Other: PR+children<={split_age} only + someone not spouse",
        f"Other: PR+children>{split_age} only + someone not spouse",
        "Other: PR+children mixed + someone not spouse",
        "Other: PR+someone not children or spouse",
        "Other",
        "Unknown",
    ]
    df["_household_label"] = df["_household_label"].where(df["_household_label"].isin(allowed_rows), "Unknown")

    # 列标签拆分（动态阈值）
    def split_row(row):
        label = row["_ref_norm"]
        age = row["_age_num"]
        if label in ("child", "Other relative", "Other non relative"):
            if age > split_age:
                return {
                    "child": f"Child>{split_age}",
                    "Other relative": f"Other relative>{split_age}",
                    "Other non relative": f"Other non relative>{split_age}",
                }[label]
            elif age >= 0:
                return {
                    "child": f"Child<={split_age}",
                    "Other relative": f"Other relative<={split_age}",
                    "Other non relative": f"Other non relative<={split_age}",
                }[label]
            else:
                # 年龄缺失/不可解析：归入 Unknown 列
                return "Unknown"
        return label
    df["_relationship_display"] = df.apply(split_row, axis=1)

    # 强制将不在预设集合中的列标签回退到 Unknown
    allowed_cols = [
        "Reference person",
        "Spouse",
        f"Child<={split_age}",
        f"Child>{split_age}",
        "Roommate or tenant",
        f"Other relative<={split_age}",
        f"Other relative>{split_age}",
        f"Other non relative<={split_age}",
        f"Other non relative>{split_age}",
        "Unknown",
    ]
    df["_relationship_display"] = df["_relationship_display"].where(df["_relationship_display"].isin(allowed_cols), "Unknown")

    # 交叉计数
    person_id_col = "region_person_id" if "region_person_id" in df.columns else pick_col([
        "person_id", "person_uid", "individual_id", "pid", "person_code", "id_person"
    ])
    if person_id_col is not None:
        pivot = (
            df.groupby(["_household_label", "_relationship_display"])[person_id_col]
              .nunique()
              .unstack(fill_value=0)
              .sort_index()
        )
    else:
        pivot = (
            df.groupby(["_household_label", "_relationship_display"])
              .size()
              .unstack(fill_value=0)
              .sort_index()
        )

    # 动态行顺序与列顺序
    row_order = [
        "Single:man",
        "Single:woman",
        "Couple:no child",
        f"Couple:child<={split_age} only",
        f"Couple:child>{split_age} only",
        "Couple:mixed children",
        f"Singleparent: father: child<={split_age} only",
        f"Singleparent: father: child>{split_age} only",
        "Singleparent: father: children mixed",
        f"Singleparent: mother: child<={split_age} only",
        f"Singleparent: mother: child>{split_age} only",
        "Singleparent: mother: children mixed",
        "Other:PR",
        f"Other: PR+Spouse+ Children<={split_age} only + someone else",
        f"Other: PR+spouse +children>{split_age} only + someone else",
        "Other: PR+spouse +children mixed + someone else",
        "Other: PR+Spouse+ someone not children",
        f"Other: PR+ child<={split_age} only",
        f"Other: PR+ child>{split_age} only",
        "Other: PR+children mixed",
        f"Other: PR+children<={split_age} only + someone not spouse",
        f"Other: PR+children>{split_age} only + someone not spouse",
        "Other: PR+children mixed + someone not spouse",
        "Other: PR+someone not children or spouse",
        "Other",
        # 增加 Unknown 行，确保 household_type=Unknown 出现在结果中
        "Unknown",
    ]
    col_order = [
        "Reference person",
        "Spouse",
        f"Child<={split_age}",
        f"Child>{split_age}",
        "Roommate or tenant",
        f"Other relative<={split_age}",
        f"Other relative>{split_age}",
        f"Other non relative<={split_age}",
        f"Other non relative>{split_age}",
        "Unknown",
    ]

    pivot = pivot.reindex(row_order).fillna(0).astype(int)
    pivot = pivot.reindex(columns=col_order).fillna(0).astype(int)

    title = f"Household-Type (refined Other) × Reference-Link × Age split at {split_age}\n{Path(agg_parquet_path).name}"
    return pivot, title


def main():
    # 新增：命令行参数
    parser = argparse.ArgumentParser(description="使用聚合Parquet/CSV生成交叉表")
    parser.add_argument(
        "--agg-parquet",
        type=str,
        default="/Users/fengzhonghui/Desktop/MOBIS/1002/1029/comprehensive_travel_time_per_person_with_tuu_20251229_152321_with_region_hh_id.csv",
        help="输入文件路径（支持 .parquet 或 .csv）",
    )
    parser.add_argument(
        "--out-png",
        type=str,
        default=str(Path(OUTPUT_DIR) / "reference_household_age_cross_counts_N_Dec_29.png"),
    )
    parser.add_argument(
        "--out-xlsx",
        type=str,
        default=str(Path(OUTPUT_DIR) / "reference_household_age_cross_counts_N_Dec_29.xlsx"),
    )
    args = parser.parse_args()

    # 修复：使用 args.agg_parquet 而不是不存在的 args.agg_parquet_path
    agg_parquet_path = Path(args.agg_parquet)
    out_png = Path(args.out_png)
    out_xlsx = Path(args.out_xlsx)

    # 使用 ExcelWriter 将三种阈值分别写入 Sheet1/Sheet2/Sheet3
    with pd.ExcelWriter(out_xlsx) as writer:
        # Sheet1：18岁
        pivot18, title18 = build_pivot_with_age_split(agg_parquet_path, 18)
        if pivot18 is not None:
            pivot18.to_excel(writer, sheet_name="Sheet1")
            print("✅ 写入 Sheet1（18岁分界）完成。")

        # Sheet2：20岁
        pivot20, title20 = build_pivot_with_age_split(agg_parquet_path, 20)
        if pivot20 is not None:
            pivot20.to_excel(writer, sheet_name="Sheet2")
            print("✅ 写入 Sheet2（20岁分界）完成。")

        # Sheet3：25岁
        pivot25, title25 = build_pivot_with_age_split(agg_parquet_path, 25)
        if pivot25 is not None:
            pivot25.to_excel(writer, sheet_name="Sheet3")
            print("✅ 写入 Sheet3（25岁分界）完成。")

    # 可选：生成一张PNG用于预览（默认用18岁）
    if pivot18 is not None:
        save_table_image(pivot18, title18, out_png)

    print(f"✅ 交叉表输出完成：Excel -> {out_xlsx}；PNG（18岁）-> {out_png}")
    return


def save_table_image(df: pd.DataFrame, title: str, out_png: Path):
    fig_width = max(6, min(28, 0.22 * (df.shape[1] + 1)))
    fig_height = max(2.5, min(24, 0.40 * (df.shape[0] + 1)))
    fig, ax = plt.subplots(figsize=(fig_width, fig_height))
    ax.axis('off')
    table = ax.table(
        cellText=df.values,
        rowLabels=df.index,
        colLabels=df.columns,
        cellLoc='center',
        loc='center'
    )
    table.auto_set_font_size(False)
    table.set_fontsize(9)
    table.scale(1, 1.2)
    ax.set_title(title, pad=12)
    fig.tight_layout()

    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=200)
    plt.close(fig)
    print(f"🖼️ PNG 已保存: {out_png}")

if __name__ == "__main__":
    main()