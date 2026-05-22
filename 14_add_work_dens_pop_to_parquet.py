#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import polars as pl
import pandas as pd
from pathlib import Path

def normalize_insee(value):
    # 统一INSEE编码：转字符串、去空白、去尾部“.0”、去连字符、转大写、数字补齐5位
    if pd.isna(value):
        return None
    s = str(value).strip()
    if s.endswith(".0"):
        s = s[:-2]
    s = s.replace(" ", "").replace("-", "").upper()
    if s.isdigit() and len(s) < 5:
        s = s.zfill(5)
    return s

def normalize_label(value):
    # 统一地名键：转字符串、去空白/连字符、去重音、转大写
    if pd.isna(value):
        return None
    s = str(value).strip()
    import unicodedata
    s = ''.join(c for c in unicodedata.normalize('NFKD', s) if not unicodedata.combining(c))
    s = s.replace(" ", "").replace("-", "").upper()
    return s

def main():
    # 输入与Excel映射
    input_parquet = "/Users/fengzhonghui/Desktop/MOBIS/1002/1029/all.household.trips.with_persons.with_tuu_home.parquet"
    mapping_excel = "/Users/fengzhonghui/Desktop/MOBIS/1002/insee_mappings/work/person_work_insee_dens_pop.xlsx"

    print("📂 读取输入Parquet...")
    df = pl.read_parquet(input_parquet)
    print("✅ 读取成功：{:,} 行，{} 列".format(df.height, len(df.columns)))

    # 输出 person_work_insee_name 非空的数量
    if "person_work_insee_name" in df.columns:
        non_null_count = df.height - df["person_work_insee_name"].null_count()
        print(f"🔢 person_work_insee_name 非空数量：{non_null_count:,}")
    else:
        print("⚠️ 未找到列 'person_work_insee_name'，无法统计非空数量。")

    # 打印 Parquet 样本，便于核对
    if "person_work_insee_name" in df.columns:
        try:
            print("📌 Parquet列 person_work_insee_name 前5条：", df["person_work_insee_name"].head(5).to_list())
        except Exception:
            print("📌 Parquet列 person_work_insee_name 前5条：", df.select(pl.col("person_work_insee_name")).head(5).to_series().to_list())
    else:
        raise KeyError("Parquet中未找到 'person_work_insee_name' 列，无法按名称匹配")

    print("📘 读取Excel映射表...")
    mapping_pd = pd.read_excel(Path(mapping_excel))
    mapping_df = pl.from_pandas(mapping_pd)
    print("✅ Excel读取成功：{:,} 行，列：{}".format(mapping_df.height, list(mapping_df.columns)))

    # 选择映射键：优先 libgeo（地名），否则 person_work_insee（代码）
    mapping_key_col = "libgeo" if "libgeo" in mapping_df.columns else "person_work_insee"
    # 选择密度列：优先 dens_pop，若不存在则 dens_poop
    density_col = "dens_pop" if "dens_pop" in mapping_df.columns else ("dens_poop" if "dens_poop" in mapping_df.columns else None)
    if density_col is None:
        raise KeyError("Excel中未发现人口密度列（需 'dens_pop' 或 'dens_poop'）")
    print(f"🧭 映射使用列：{mapping_key_col}，密度列：{density_col}")

    # 打印 Excel 样本
    try:
        print(f"📌 Excel列 {mapping_key_col} 前5条：", mapping_df[mapping_key_col].head(5).to_list())
    except Exception:
        print(f"📌 Excel列 {mapping_key_col} 前5条：", mapping_df.select(pl.col(mapping_key_col)).head(5).to_series().to_list())

    print("🧹 清洗并标准化连接键...")
    # df侧：名称统一
    df = df.with_columns(
        pl.col("person_work_insee_name").map_elements(normalize_label, return_dtype=pl.Utf8).alias("work_insee_key")
    )

    # 映射侧：根据键类型选择清洗
    if mapping_key_col == "libgeo":
        mapping_df = mapping_df.with_columns(
            pl.col(mapping_key_col).map_elements(normalize_label, return_dtype=pl.Utf8).alias("work_insee_key")
        ).select(["work_insee_key", density_col]).unique()
    else:
        mapping_df = mapping_df.with_columns(
            pl.col(mapping_key_col).map_elements(normalize_insee, return_dtype=pl.Utf8).alias("work_insee_key")
        ).select(["work_insee_key", density_col]).unique()

    # 连接前的键覆盖统计与样本
    df_key_df = df.select(pl.col("work_insee_key")).drop_nulls().unique()
    map_key_df = mapping_df.select(pl.col("work_insee_key")).drop_nulls().unique()
    intersect_df = df_key_df.join(map_key_df, on="work_insee_key", how="inner")
    print(f"🔍 键覆盖：df非空={df_key_df.height:,}，映射非空={map_key_df.height:,}，交集={intersect_df.height:,}")
    try:
        df_samples = df_key_df["work_insee_key"].head(5).to_list()
        map_samples = map_key_df["work_insee_key"].head(5).to_list()
    except Exception:
        df_samples = df_key_df.head(5).to_series().to_list()
        map_samples = map_key_df.head(5).to_series().to_list()
    print("🧪 df键样本：", df_samples)
    print("🧪 映射键样本：", map_samples)

    print("🔄 左连接映射到Parquet...")
    before_cols = len(df.columns)
    df = df.join(mapping_df, on="work_insee_key", how="left")

    # 若已存在 work_dens_pop，先删除避免重复命名
    if "work_dens_pop" in df.columns:
        print("ℹ️ 检测到已存在 'work_dens_pop' 列，删除以避免重复命名。")
        df = df.drop("work_dens_pop")

    df = df.rename({density_col: "work_dens_pop"}).drop("work_insee_key")
    after_cols = len(df.columns)

    matched = int(df["work_dens_pop"].is_not_null().sum())
    total = len(df)
    print(f"✅ 连接完成：匹配 {matched:,}/{total:,} 个体，列数 {before_cols} → {after_cols}")

    # 打印 work_dens_pop 前10条取值
    try:
        top10 = df["work_dens_pop"].head(10).to_list()
    except Exception:
        top10 = df.select(pl.col("work_dens_pop")).head(10).to_series().to_list()
    print("📌 work_dens_pop 前10条：", top10)

    # 覆盖输出到原Parquet（同一路径）
    output_path = Path(input_parquet)
    print(f"💾 覆盖写出到：{output_path}")
    df.write_parquet(output_path)
    print("🎉 完成")

if __name__ == "__main__":
    main()