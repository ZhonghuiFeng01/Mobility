#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import polars as pl
import pandas as pd
from pathlib import Path

def normalize_insee(value):
    # 统一INSEE编码：转字符串、去空白、去尾部“.0”
    if pd.isna(value):
        return None
    s = str(value).strip()
    if s.endswith(".0"):
        s = s[:-2]
    s = s.replace(" ", "")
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
    input_parquet = "/Users/fengzhonghui/Desktop/MOBIS/1002/all.household.trips.with_persons.with_tuu_home.parquet"
    mapping_excel = "/Users/fengzhonghui/Desktop/MOBIS/1002/insee_mappings/person_home_insee_dens_pop.xlsx"
    output_dir = Path("/Users/fengzhonghui/Desktop/MOBIS/1002/1029")

    print("📂 读取输入Parquet...")
    df = pl.read_parquet(input_parquet)
    print("✅ 读取成功：{:,} 行，{} 列".format(df.height, len(df.columns)))

    # 打印 Parquet 样本，便于核对
    if "person_home_insee" in df.columns:
        try:
            print("📌 Parquet列 person_home_insee 前5条：", df["person_home_insee"].head(5).to_list())
        except Exception:
            print("📌 Parquet列 person_home_insee 前5条：", df.select(pl.col("person_home_insee")).head(5).to_series().to_list())
    if "home_insee_name" in df.columns:
        try:
            print("📌 Parquet列 home_insee_name 前5条：", df["home_insee_name"].head(5).to_list())
        except Exception:
            print("📌 Parquet列 home_insee_name 前5条：", df.select(pl.col("home_insee_name")).head(5).to_series().to_list())

    # 连接键改为 home_insee_name
    join_key_col = "home_insee_name"
    if join_key_col not in df.columns:
        raise KeyError("Parquet中未找到 'home_insee_name' 列，无法按名称匹配")
    print("🔗 使用键列连接：home_insee_name")

    # 读取Excel映射表（在使用 mapping_df 之前）
    print("📘 读取Excel映射表...")
    excel_file = Path("/Users/fengzhonghui/Desktop/MOBIS/1002/insee_mappings/person_home_insee_dens_pop.xlsx")
    mapping_pd = pd.read_excel(excel_file)
    mapping_df = pl.from_pandas(mapping_pd)
    print("✅ Excel读取成功：{:,} 行，列：{}".format(mapping_df.height, list(mapping_df.columns)))

    # 选择映射键：优先 libgeo（地名），否则 person_home_insee（代码）
    mapping_key_col = "libgeo" if "libgeo" in mapping_df.columns else "person_home_insee"
    print(f"🧭 映射使用列：{mapping_key_col}")

    print("🧹 清洗并标准化连接键...")
    
    # Standardize keys
    if mapping_key_col == "libgeo":
        df = df.with_columns(
            pl.col(join_key_col).map_elements(normalize_label, return_dtype=pl.Utf8).alias("home_insee_key")
        )
        mapping_df = mapping_df.with_columns(
            pl.col(mapping_key_col).map_elements(normalize_label, return_dtype=pl.Utf8).alias("home_insee_key")
        )
    else:
        df = df.with_columns(
            pl.col(join_key_col).map_elements(normalize_label, return_dtype=pl.Utf8).alias("home_insee_key")
        )
        mapping_df = mapping_df.with_columns(
            pl.col(mapping_key_col).map_elements(normalize_insee, return_dtype=pl.Utf8).alias("home_insee_key")
        )
        
    # Handle duplicates in mapping
    if "an_used" in mapping_df.columns:
        print("ℹ️ 处理映射表重复项：按年份(an_used)倒序优先保留最新值")
        mapping_df = mapping_df.select(["home_insee_key", "dens_pop", "an_used"]) \
            .sort(["home_insee_key", "an_used"], descending=[False, True]) \
            .unique(subset=["home_insee_key"], keep="first") \
            .select(["home_insee_key", "dens_pop"])
    else:
        print("⚠️ 警告：未找到年份列，对重复键取平均值")
        mapping_df = mapping_df.group_by("home_insee_key").agg(pl.col("dens_pop").mean())

    # 连接前的键覆盖统计与样本
    df_key_df = df.select(pl.col("home_insee_key")).drop_nulls().unique()
    map_key_df = mapping_df.select(pl.col("home_insee_key")).drop_nulls().unique()
    intersect_df = df_key_df.join(map_key_df, on="home_insee_key", how="inner")
    print(f"🔍 键覆盖：df非空={df_key_df.height:,}，映射非空={map_key_df.height:,}，交集={intersect_df.height:,}")
    try:
        df_samples = df_key_df["home_insee_key"].head(5).to_list()
        map_samples = map_key_df["home_insee_key"].head(5).to_list()
    except Exception:
        df_samples = df_key_df.head(5).to_series().to_list()
        map_samples = map_key_df.head(5).to_series().to_list()
    print("🧪 df键样本：", df_samples)
    print("🧪 映射键样本：", map_samples)

    print("🔄 左连接映射到Parquet...")
    before_cols = len(df.columns)
    df = df.join(mapping_df, on="home_insee_key", how="left")
    df = df.rename({"dens_pop": "home_dens_pop"}).drop("home_insee_key")
    after_cols = len(df.columns)

    matched = int(df["home_dens_pop"].is_not_null().sum())
    total = len(df)
    print(f"✅ 连接完成：匹配 {matched:,}/{total:,} 个体，列数 {before_cols} → {after_cols}")

    # 打印 home_dens_pop 前10条取值
    try:
        top10 = df["home_dens_pop"].head(10).to_list()
    except Exception:
        top10 = df.select(pl.col("home_dens_pop")).head(10).to_series().to_list()
    print("📌 home_dens_pop 前10条：", top10)

    # 写出保持原文件名到目标目录
    output_dir = Path("/Users/fengzhonghui/Desktop/MOBIS/1002/1029")
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / Path(input_parquet).name
    print(f"💾 写出到：{output_path}")
    df.write_parquet(output_path)
    print("🎉 完成")

if __name__ == "__main__":
    main()