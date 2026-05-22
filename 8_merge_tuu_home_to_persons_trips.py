#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
将all.household.trips.with_tuu_home.parquet中的tuu_home列合并到
all.household.trips.with_persons.parquet数据集中
合并键：region + person_id的组合
输出：all.household.trips.with_persons.with_tuu_home.parquet
"""

import polars as pl
import pandas as pd
import os
from pathlib import Path
from datetime import datetime

def merge_tuu_home_to_persons_trips():
    """
    合并tuu_home数据到persons trips数据中
    """
    print(f"🔄 开始合并TUU_HOME到persons trips数据 - {datetime.now()}")
    print("=" * 70)
    
    # 文件路径
    tuu_home_file = "/Users/fengzhonghui/Desktop/MOBIS/1002/trips_household/all.household.trips.with_tuu_home.parquet"
    persons_trips_file = "/Users/fengzhonghui/Desktop/MOBIS/1002/trips_household/all.household.trips.with_persons.parquet"
    output_file = "/Users/fengzhonghui/Desktop/MOBIS/1002/all.household.trips.with_persons.with_tuu_home.parquet"
    
    # 检查输入文件是否存在
    if not os.path.exists(tuu_home_file):
        print(f"❌ TUU_HOME文件不存在: {tuu_home_file}")
        return False
    
    if not os.path.exists(persons_trips_file):
        print(f"❌ Persons trips文件不存在: {persons_trips_file}")
        return False
    
    try:
        # 1. 读取TUU_HOME数据
        print(f"\n📂 读取TUU_HOME数据...")
        tuu_home_df = pl.read_parquet(tuu_home_file)
        print(f"   ✅ TUU_HOME数据: {len(tuu_home_df):,} 行, {len(tuu_home_df.columns)} 列")
        
        # 检查TUU_HOME数据的关键列
        required_tuu_cols = ['region', 'person_id', 'tuu_home']
        missing_tuu_cols = [col for col in required_tuu_cols if col not in tuu_home_df.columns]
        
        if missing_tuu_cols:
            print(f"   ❌ TUU_HOME数据缺少必要列: {missing_tuu_cols}")
            print(f"   可用列: {tuu_home_df.columns}")
            return False
        
        # 统一数据类型：将person_id转换为Int32
        print(f"   🔧 统一TUU_HOME数据类型 (person_id -> Int32)...")
        tuu_home_df = tuu_home_df.with_columns([
            pl.col("person_id").cast(pl.Int32).alias("person_id")
        ])
        
        # 创建TUU_HOME的合并键
        print(f"   🔑 创建TUU_HOME合并键 (region + person_id)...")
        tuu_home_df = tuu_home_df.with_columns(
            (pl.col('region').cast(pl.Utf8) + "_" + pl.col('person_id').cast(pl.Utf8)).alias('merge_key')
        )
        
        # 选择需要的列：merge_key 和 tuu_home
        tuu_subset = tuu_home_df.select(['merge_key', 'tuu_home']).unique(subset=['merge_key'])
        print(f"   📊 TUU_HOME唯一合并键数量: {len(tuu_subset):,}")
        print(f"   📊 TUU_HOME非空值数量: {tuu_subset['tuu_home'].drop_nulls().len():,}")
        
        # 2. 读取Persons trips数据
        print(f"\n👥 读取Persons trips数据...")
        persons_df = pl.read_parquet(persons_trips_file)
        print(f"   ✅ Persons trips数据: {len(persons_df):,} 行, {len(persons_df.columns)} 列")
        
        # 检查Persons数据的关键列
        required_persons_cols = ['region', 'person_id']
        missing_persons_cols = [col for col in required_persons_cols if col not in persons_df.columns]
        
        if missing_persons_cols:
            print(f"   ❌ Persons数据缺少必要列: {missing_persons_cols}")
            print(f"   可用列: {persons_df.columns}")
            return False
        
        # 统一数据类型：将person_id转换为Int32
        print(f"   🔧 统一Persons数据类型 (person_id -> Int32)...")
        persons_df = persons_df.with_columns([
            pl.col("person_id").cast(pl.Int32).alias("person_id")
        ])
        
        # 创建Persons的合并键
        print(f"   🔑 创建Persons合并键 (region + person_id)...")
        persons_df = persons_df.with_columns(
            (pl.col('region').cast(pl.Utf8) + "_" + pl.col('person_id').cast(pl.Utf8)).alias('merge_key')
        )
        
        print(f"   📊 Persons唯一合并键数量: {persons_df['merge_key'].n_unique():,}")
        
        # 3. 执行左连接合并
        print(f"\n🔗 执行数据合并 (左连接)...")
        merged_df = persons_df.join(
            tuu_subset,
            on='merge_key',
            how='left'
        )
        
        print(f"   ✅ 合并完成: {len(merged_df):,} 行, {len(merged_df.columns)} 列")
        
        # 删除临时的merge_key列
        merged_df = merged_df.drop('merge_key')
        
        # 4. 验证合并结果
        print(f"\n📊 合并结果验证:")
        print(f"   总记录数: {len(merged_df):,}")
        print(f"   有TUU_HOME值的记录: {merged_df['tuu_home'].drop_nulls().len():,}")
        print(f"   TUU_HOME覆盖率: {merged_df['tuu_home'].drop_nulls().len() / len(merged_df) * 100:.2f}%")
        
        # 检查是否达到预期的120万条记录
        if len(merged_df) < 1200000:
            print(f"   ⚠️ 警告: 记录数({len(merged_df):,})少于预期的120万条")
        else:
            print(f"   ✅ 记录数符合预期 (≥120万条)")
        
        # 5. 保存结果
        print(f"\n💾 保存合并结果...")
        
        # 确保输出目录存在
        output_dir = os.path.dirname(output_file)
        os.makedirs(output_dir, exist_ok=True)
        
        # 保存为Parquet文件
        merged_df.write_parquet(output_file)
        
        # 验证输出文件
        if os.path.exists(output_file):
            file_size = os.path.getsize(output_file) / (1024**3)  # GB
            print(f"   ✅ 文件保存成功: {output_file}")
            print(f"   📦 文件大小: {file_size:.2f} GB")
            
            # 验证保存的文件
            verification_df = pl.read_parquet(output_file)
            print(f"   🔍 验证: {len(verification_df):,} 行, {len(verification_df.columns)} 列")
            
            return True
        else:
            print(f"   ❌ 文件保存失败")
            return False
            
    except Exception as e:
        print(f"❌ 合并过程中出错: {e}")
        import traceback
        traceback.print_exc()
        return False

def main():
    """
    主函数
    """
    success = merge_tuu_home_to_persons_trips()
    
    if success:
        print(f"\n🎉 合并成功完成!")
        print(f"输出文件: /Users/fengzhonghui/Desktop/Mobisurvstd/person_household_trips/all.household.trips.with_persons.with_tuu_home.parquet")
    else:
        print(f"\n❌ 合并失败")

if __name__ == "__main__":
    main()