import os
import re
import unicodedata
from typing import Optional

import polars as pl


PARQUET_PATH = "/Users/fengzhonghui/Desktop/MOBIS/1002/all.household.trips.with_persons.with_tuu_home.parquet"
# 使用“工作地版”的 dens_pop 映射（上一脚本输出）
DENS_XLSX_PATH = "/Users/fengzhonghui/Desktop/MOBIS/1002/insee_mappings/work/person_work_insee_dens_pop.xlsx"
OUTPUT_XLSX = "/Users/fengzhonghui/Desktop/MOBIS/1002/insee_mappings/weighted_pop_dens_by_region_work.xlsx"


def normalize_name(s: Optional[str]) -> str:
    if s is None:
        return ""
    s = s.strip().lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"\bst[\s\-]", "saint ", s)
    s = re.sub(r"^st[\s\-]", "saint ", s)
    s = re.sub(r"[^a-z0-9]", "", s)
    return s


def extract_region(value: Optional[str]) -> Optional[str]:
    # 规则：截到第一次出现的 19XX/20XX 年份，并“包含该年份”
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None

    m_region = re.search(r"region\s*[:=]\s*", s, flags=re.IGNORECASE)
    if m_region:
        tail = s[m_region.end():]
        m_year = re.search(r"(?:19|20)\d{2}", tail)
        if m_year:
            reg = tail[:m_year.end()].strip().rstrip("_-/:| ;")
            return reg.upper() if reg else None
        for t in re.split(r"[\s\|\-_,;]+", tail):
            tt = t.strip()
            if tt:
                return tt.upper()
        return None

    m_year_all = re.search(r"(?:19|20)\d{2}", s)
    if m_year_all:
        reg = s[:m_year_all.end()].strip().rstrip("_-/:| ;")
        return reg.upper() if reg else None

    tokens = re.split(r"[\s\|\-_,;]+", s)
    noise = {"person", "id", "year", "annee", "an", "region", "reg"}
    for t in tokens:
        tt = t.strip()
        if not tt:
            continue
        if tt.lower() in noise:
            continue
        if re.fullmatch(r"\d+", tt):
            continue
        if re.match(r"^(fr|[A-Za-z])", tt):
            return tt.upper()
    return None


def choose_weight_col(df: pl.DataFrame) -> str:
    # 严格优先 person_sample_weight_surveyed；缺失则报错
    if "person_sample_weight_surveyed" in df.columns:
        return "person_sample_weight_surveyed"
    raise ValueError("未找到权重列 'person_sample_weight_surveyed'，请在 parquet 中提供该列。")


def read_work_dens_mapping_xlsx(path: str) -> pl.DataFrame:
    import pandas as pd
    if not os.path.exists(path):
        raise FileNotFoundError(f"未找到工作地 dens_pop 映射 xlsx: {path}")
    # 优先读指定的工作表
    try:
        df = pd.read_excel(path, engine="openpyxl", sheet_name="person_work_insee_dens_pop")
    except Exception:
        # 回退到默认表
        df = pd.read_excel(path, engine="openpyxl")
    cols = {c.strip(): c for c in df.columns}

    # 映射文件需至少包含 label 与 dens_pop 两列
    # 按输出规范，label 列为 person_work_insee
    label_col = None
    for cand in ["person_work_insee", "person_work_insee_name", "work_insee_name", "label"]:
        if cand in cols:
            label_col = cols[cand]
            break
    if label_col is None or "dens_pop" not in cols:
        raise ValueError("映射文件需包含 'person_work_insee'（或同义列）与 'dens_pop' 两列")

    # 仅保留需要的列
    df2 = df[[label_col, cols["dens_pop"]]].rename(
        columns={label_col: "person_work_insee", cols["dens_pop"]: "dens_pop"}
    )
    df2 = df2.dropna(subset=["person_work_insee"])
    df2["norm_label"] = df2["person_work_insee"].map(normalize_name)
    return pl.DataFrame(df2)


def main():
    # 读取 dens 映射（工作地版）
    df_map = read_work_dens_mapping_xlsx(DENS_XLSX_PATH)

    # 读取问卷 parquet
    if not os.path.exists(PARQUET_PATH):
        raise FileNotFoundError(f"未找到 parquet: {PARQUET_PATH}")
    df = pl.read_parquet(PARQUET_PATH)

    # 标签列识别（工作地标签）
    label_candidates = ["person_work_insee_name", "work_insee_name", "person_work_insee", "label"]
    label_col = next((c for c in label_candidates if c in df.columns), None)
    if label_col is None:
        raise ValueError(f"parquet 中未找到工作地标签列，候选为: {label_candidates}")

    # 权重列
    weight_col = choose_weight_col(df)

    # region_person_id 列
    rp_col = "region_person_id"
    if rp_col not in df.columns:
        raise ValueError("parquet 中未找到列 'region_person_id'")

    # 归一化标签以关联 dens_pop
    df = df.with_columns([
        pl.col(label_col).cast(pl.Utf8).alias("label_raw"),
        pl.col(label_col).cast(pl.Utf8).map_elements(normalize_name).alias("norm_label"),
    ])

    # 关联 dens_pop（左连接）
    df_join = df.join(df_map.select(["norm_label", "dens_pop"]), on="norm_label", how="left")

    # 抽取 region
    df_join = df_join.with_columns([
        pl.col(rp_col).cast(pl.Utf8).map_elements(extract_region).alias("region"),
    ])

    # 过滤有效数据，并确保数值类型
    df_valid = df_join.filter(
        pl.col("region").is_not_null()
        & pl.col("dens_pop").is_not_null()
        & pl.col(weight_col).is_not_null()
        & (pl.col(weight_col) > 0)
    ).select(["region", "dens_pop", weight_col]).with_columns([
        pl.col("dens_pop").cast(pl.Float64),
        pl.col(weight_col).cast(pl.Float64),
    ])

    # 为避免重复记录（例如按行/出行），按三列去重后再聚合
    df_person_level = df_valid.unique()

    # 分组聚合：先求加权和与权重和，再计算加权平均
    df_agg = (
        df_person_level
        .group_by("region")
        .agg([
            (pl.col("dens_pop") * pl.col(weight_col)).sum().alias("sum_weighted_dens"),
            pl.col(weight_col).sum().alias("sum_weight"),
            pl.count().alias("n_records"),
        ])
        .with_columns([
            pl.when(pl.col("sum_weight") > 0)
              .then(pl.col("sum_weighted_dens") / pl.col("sum_weight"))
              .otherwise(None)
              .alias("weighted_pop_dens")
        ])
        .select(["region", "weighted_pop_dens", "sum_weight", "n_records"])
        .sort("region")
    )

    # 写出 xlsx（若缺少 openpyxl 则回退 csv）
    import pandas as pd
    os.makedirs(os.path.dirname(OUTPUT_XLSX), exist_ok=True)
    try:
        with pd.ExcelWriter(OUTPUT_XLSX, engine="openpyxl") as writer:
            df_agg.to_pandas().to_excel(writer, index=False, sheet_name="weighted_pop_dens_by_region")
        print("✅ 已生成（工作地版）地区加权人口密度 xlsx")
        print(f"   输出: {OUTPUT_XLSX}")
    except Exception as e:
        print(f"⚠️ 写 xlsx 失败（可能缺少 openpyxl），回退写 CSV: {e}")
        fallback_csv = OUTPUT_XLSX.replace(".xlsx", ".csv")
        df_agg.write_csv(fallback_csv)
        print(f"✅ 已生成 CSV: {fallback_csv}")


if __name__ == "__main__":
    main()