#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
合并所有78个城市的trips和households数据脚本
将 /Users/fengzhonghui/Desktop/NewStd 中所有城市的trips.parquet和households.parquet文件合并
输出到 /Users/fengzhonghui/Desktop/NewStd/trips_household/all.household.trips.parquet
"""

import polars as pl
import pandas as pd
import os
from pathlib import Path
import glob
from datetime import datetime

def get_all_city_directories():
    """
    获取所有城市目录
    """
    print("🏙️ 扫描所有城市目录...")
    
    base_dir = Path("/Users/fengzhonghui/Desktop/NewStd")
    city_dirs = []
    
    # 扫描所有子目录，排除特殊目录
    exclude_dirs = {'Commuting', 'Weight', 'commuting_household', 'trips_household', 'tuu_mapping_all'}
    
    for item in base_dir.iterdir():
        if item.is_dir() and item.name not in exclude_dirs:
            # 检查是否包含trips.parquet和households.parquet
            trips_file = item / "trips.parquet"
            households_file = item / "households.parquet"
            
            if trips_file.exists() and households_file.exists():
                city_dirs.append(item)
                print(f"  ✅ 找到城市: {item.name}")
            else:
                print(f"  ⚠️ 跳过 {item.name} (缺少必要文件)")
    
    print(f"📊 总共找到 {len(city_dirs)} 个有效城市目录")
    return city_dirs

def load_trips_data(city_dirs):
    """
    加载所有城市的trips数据
    """
    print("\n🚗 加载trips数据...")
    
    all_trips_data = []
    successful_regions = []
    reference_schema = None
    
    for city_dir in city_dirs:
        city_name = city_dir.name
        trips_file = city_dir / "trips.parquet"
        
        print(f"  📂 加载 {city_name} trips数据")
        
        try:
            df = pl.read_parquet(trips_file)
            # 添加地区标识
            df = df.with_columns(pl.lit(city_name).alias('region'))
            
            # 如果是第一个文件，保存schema作为参考
            if reference_schema is None:
                reference_schema = df.schema
            else:
                # 统一schema，将所有数值列转换为Float64
                for col_name, col_type in reference_schema.items():
                    if col_name in df.columns:
                        if col_type in [pl.Int64, pl.Float64] and df[col_name].dtype in [pl.Int64, pl.Float64]:
                            df = df.with_columns(df[col_name].cast(pl.Float64))
                        elif col_type != df[col_name].dtype:
                            # 尝试转换为参考类型
                            try:
                                df = df.with_columns(df[col_name].cast(col_type))
                            except:
                                # 如果转换失败，转换为字符串类型
                                df = df.with_columns(df[col_name].cast(pl.Utf8))
                                reference_schema[col_name] = pl.Utf8
            
            all_trips_data.append(df)
            successful_regions.append(city_name)
            print(f"    ✅ 成功加载 {len(df)} 条trips记录")
        except Exception as e:
            print(f"    ❌ 加载失败: {str(e)}")
            continue
    
    if not all_trips_data:
        print("❌ 没有成功加载任何trips数据")
        return None, []
    
    # 最终统一所有DataFrame的schema
    unified_data = []
    for df in all_trips_data:
        # 确保所有数值列都是Float64类型
        for col_name in df.columns:
            if df[col_name].dtype in [pl.Int64, pl.Int32, pl.Int16, pl.Int8]:
                df = df.with_columns(df[col_name].cast(pl.Float64))
        unified_data.append(df)
    
    # 合并所有trips数据
    combined_trips = pl.concat(unified_data, how="vertical")
    print(f"✅ 合并完成，总计 {len(combined_trips)} 条trips记录")
    
    return combined_trips, successful_regions

def load_household_data(city_dirs, successful_regions):
    """
    加载对应城市的households数据
    """
    print("\n🏠 加载households数据...")
    
    all_household_data = []
    successful_household_regions = []
    reference_schema = None
    
    # 创建城市目录映射
    city_dir_map = {city_dir.name: city_dir for city_dir in city_dirs}
    
    for region in successful_regions:
        if region in city_dir_map:
            city_dir = city_dir_map[region]
            household_file = city_dir / "households.parquet"
            
            print(f"  📂 加载 {region} households数据")
            try:
                df = pl.read_parquet(household_file)
                # 添加地区标识
                df = df.with_columns(pl.lit(region).alias('region'))
                
                # 如果是第一个文件，保存schema作为参考
                if reference_schema is None:
                    reference_schema = df.schema
                else:
                    # 统一schema处理
                    for col_name, col_type in reference_schema.items():
                        if col_name in df.columns:
                            # 处理数值类型统一
                            if col_type in [pl.Int64, pl.Float64] and df[col_name].dtype in [pl.Int64, pl.Float64]:
                                df = df.with_columns(df[col_name].cast(pl.Float64))
                            # 处理结构体类型冲突 - 转换为字符串
                            elif col_type != df[col_name].dtype and (str(col_type).startswith('Struct') or str(df[col_name].dtype).startswith('Struct')):
                                try:
                                    # 将结构体转换为JSON字符串
                                    df = df.with_columns(df[col_name].cast(pl.Utf8))
                                    reference_schema[col_name] = pl.Utf8
                                except:
                                    # 如果转换失败，删除该列
                                    df = df.drop(col_name)
                                    if col_name in reference_schema:
                                        del reference_schema[col_name]
                            elif col_type != df[col_name].dtype:
                                # 其他类型不匹配的情况
                                try:
                                    df = df.with_columns(df[col_name].cast(col_type))
                                except:
                                    # 转换失败则转为字符串
                                    df = df.with_columns(df[col_name].cast(pl.Utf8))
                                    reference_schema[col_name] = pl.Utf8
                        else:
                            # 如果列不存在，添加空列
                            if col_type == pl.Utf8:
                                df = df.with_columns(pl.lit(None).cast(pl.Utf8).alias(col_name))
                            elif col_type == pl.Float64:
                                df = df.with_columns(pl.lit(None).cast(pl.Float64).alias(col_name))
                            else:
                                df = df.with_columns(pl.lit(None).cast(pl.Utf8).alias(col_name))
                    
                    # 删除参考schema中不存在的列
                    cols_to_keep = [col for col in df.columns if col in reference_schema or col == 'region']
                    df = df.select(cols_to_keep)
                
                all_household_data.append(df)
                successful_household_regions.append(region)
                print(f"    ✅ 成功加载 {len(df)} 条households记录")
            except Exception as e:
                print(f"    ❌ 加载失败: {str(e)}")
                continue
        else:
            print(f"  ⚠️ {region} 没有找到对应的城市目录")
    
    if not all_household_data:
        print("❌ 没有成功加载任何households数据")
        return None, []
    
    # 最终统一所有DataFrame的schema
    unified_data = []
    for df in all_household_data:
        # 确保所有数值列都是Float64类型
        for col_name in df.columns:
            if df[col_name].dtype in [pl.Int64, pl.Int32, pl.Int16, pl.Int8]:
                df = df.with_columns(df[col_name].cast(pl.Float64))
            # 处理剩余的结构体类型
            elif str(df[col_name].dtype).startswith('Struct'):
                try:
                    df = df.with_columns(df[col_name].cast(pl.Utf8))
                except:
                    df = df.drop(col_name)
        unified_data.append(df)
    
    # 合并所有households数据
    combined_household = pl.concat(unified_data, how="vertical")
    print(f"✅ 合并完成，总计 {len(combined_household)} 条households记录")
    
    return combined_household, successful_household_regions

def merge_trips_household_data(trips_df, household_df):
    """
    合并trips数据和households数据
    """
    print("\n🔗 合并trips数据和households数据...")
    
    # 检查可用的连接字段
    trips_cols = set(trips_df.columns)
    household_cols = set(household_df.columns)
    
    print(f"  🔍 trips数据列: {sorted(list(trips_cols)[:10])}...")
    print(f"  🔍 households数据列: {sorted(list(household_cols)[:10])}...")
    
    # 寻找可能的连接字段
    possible_join_keys = trips_cols.intersection(household_cols)
    possible_join_keys.discard('region')  # 移除region字段，因为这是我们添加的
    
    print(f"  🔑 可能的连接字段: {sorted(list(possible_join_keys))}")
    
    # 尝试使用常见的连接字段
    join_keys = []
    for key in ['household_id', 'hh_id', 'id_household', 'menage_id']:
        if key in possible_join_keys:
            join_keys.append(key)
            break
    
    # 添加region作为连接字段
    join_keys.append('region')
    
    if len(join_keys) == 1:  # 只有region
        print("  ⚠️ 没有找到合适的家庭ID连接字段，将只基于地区进行连接")
        print("  ⚠️ 这可能导致数据重复，建议检查数据结构")
    
    print(f"  🔗 使用连接字段: {join_keys}")
    
    try:
        # 执行左连接
        merged_df = trips_df.join(
            household_df, 
            on=join_keys, 
            how='left',
            suffix='_household'
        )
        
        print(f"  ✅ 合并成功，结果包含 {len(merged_df)} 条记录")
        print(f"  📊 原trips数据: {len(trips_df)} 条")
        print(f"  📊 原households数据: {len(household_df)} 条")
        print(f"  📊 合并后数据: {len(merged_df)} 条")
        
        # 生成region与person_id结合的新id
        print("\n🆔 生成region与person_id结合的新id...")
        
        # 查找person_id列
        person_id_col = None
        for col in ['person_id', 'id_person', 'individual_id', 'id_individual', 'personne_id']:
            if col in merged_df.columns:
                person_id_col = col
                break
        
        if person_id_col is None:
            print("  ⚠️ 未找到person_id相关列，将使用行号作为person_id")
            # 如果没有找到person_id列，创建一个基于行号的person_id
            merged_df = merged_df.with_row_count(name='person_id')
            person_id_col = 'person_id'
        
        print(f"  🔍 使用person_id列: {person_id_col}")
        
        # 生成初始复合ID: region_personid
        merged_df = merged_df.with_columns(
            (pl.col('region').cast(pl.Utf8) + "_" + pl.col(person_id_col).cast(pl.Utf8)).alias('region_person_id_temp')
        )
        
        # 检查重复并添加递增后缀
        print("  🔄 处理重复ID并添加递增后缀...")
        
        # 计算每个ID的出现次数
        id_counts = merged_df.group_by('region_person_id_temp').agg(
            pl.count().alias('count')
        )
        
        # 为重复的ID添加序号
        merged_df = merged_df.with_columns(
            pl.int_range(pl.len()).over('region_person_id_temp').alias('duplicate_rank')
        )
        
        # 生成最终的region_person_id，重复时添加_2, _3等后缀
        merged_df = merged_df.with_columns(
            pl.when(pl.col('duplicate_rank') == 0)
            .then(pl.col('region_person_id_temp'))
            .otherwise(
                pl.col('region_person_id_temp') + "_" + (pl.col('duplicate_rank') + 1).cast(pl.Utf8)
            ).alias('region_person_id')
        )
        
        # 删除临时列
        merged_df = merged_df.drop(['region_person_id_temp', 'duplicate_rank'])
        
        print(f"  ✅ 成功生成region_person_id列")
        
        # 显示一些示例
        if len(merged_df) > 0:
            sample_ids = merged_df.select(['region', person_id_col, 'region_person_id']).head(10)
            print("  📋 示例复合ID:")
            for row in sample_ids.iter_rows(named=True):
                print(f"    {row['region']} + {row[person_id_col]} → {row['region_person_id']}")
        
        # 检查复合ID的唯一性
        unique_count = merged_df.select('region_person_id').n_unique()
        total_count = len(merged_df)
        print(f"  📊 复合ID统计: {unique_count:,} 个唯一ID / {total_count:,} 条记录")
        
        if unique_count < total_count:
            print(f"  ⚠️ 仍有重复的复合ID，重复率: {((total_count - unique_count) / total_count * 100):.2f}%")
        else:
            print("  ✅ 所有复合ID都是唯一的")
        
        # 统计添加了后缀的ID数量
        suffix_count = merged_df.filter(pl.col('region_person_id').str.contains("_\\d+$")).height
        if suffix_count > 0:
            print(f"  🔢 添加了数字后缀的ID数量: {suffix_count:,} 个")
            
            # 统计各种后缀的分布
            print("  📊 后缀分布统计:")
            for suffix_num in range(2, 6):  # 检查_2到_5
                count = merged_df.filter(pl.col('region_person_id').str.ends_with(f"_{suffix_num}")).height
                if count > 0:
                    print(f"    _{suffix_num}尾缀: {count:,} 个")
        else:
            print("  ✅ 没有重复ID，无需添加后缀")
        
        return merged_df
        
    except Exception as e:
        print(f"  ❌ 合并失败: {str(e)}")
        return None

def save_merged_data(merged_df, output_dir):
    """
    保存合并后的数据
    """
    print("\n💾 保存合并数据...")
    
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # 保存为指定的文件名
    output_file = output_dir / "all.household.trips.parquet"
    
    try:
        merged_df.write_parquet(output_file)
        print(f"  ✅ 数据已保存到: {output_file}")
        print(f"  📊 保存了 {len(merged_df)} 条记录")
        
        # 生成时间戳
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # 保存数据摘要
        summary_file = output_dir / f"merge_summary_{timestamp}.txt"
        with open(summary_file, 'w', encoding='utf-8') as f:
            f.write(f"所有城市trips和households数据合并摘要\n")
            f.write(f"="*60 + "\n")
            f.write(f"合并时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"总记录数: {len(merged_df):,}\n")
            f.write(f"总列数: {len(merged_df.columns)}\n")
            f.write(f"\n列名:\n")
            for i, col in enumerate(merged_df.columns, 1):
                f.write(f"{i:3d}. {col}\n")
        
        print(f"  📄 摘要已保存到: {summary_file}")
        
        return output_file, summary_file
        
    except Exception as e:
        print(f"  ❌ 保存失败: {str(e)}")
        return None, None

def main():
    """
    主函数
    """
    print("🚀 开始合并所有城市的trips和households数据")
    print("="*70)
    print(f"开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    try:
        # 1. 获取所有城市目录
        city_dirs = get_all_city_directories()
        if not city_dirs:
            print("❌ 没有找到任何有效的城市目录")
            return
        
        # 2. 加载trips数据
        trips_df, trips_regions = load_trips_data(city_dirs)
        if trips_df is None:
            return
        
        # 3. 加载households数据
        household_df, household_regions = load_household_data(city_dirs, trips_regions)
        if household_df is None:
            return
        
        # 4. 合并数据
        merged_df = merge_trips_household_data(trips_df, household_df)
        if merged_df is None:
            return
        
        # 5. 保存合并数据
        output_dir = "/Users/fengzhonghui/Desktop/MOBIS/1002/trips_household"
        output_file, summary_file = save_merged_data(merged_df, output_dir)
        
        if output_file:
            print(f"\n🎉 数据合并完成！")
            print(f"📁 输出文件: {output_file}")
            print(f"📄 摘要文件: {summary_file}")
            print(f"📊 成功处理 {len(trips_regions)} 个城市的数据")
            print(f"📊 最终数据包含 {len(merged_df)} 条记录")
        
    except Exception as e:
        print(f"❌ 处理过程中发生错误: {str(e)}")
        import traceback
        traceback.print_exc()
    
    print(f"\n🏁 处理完成: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

if __name__ == "__main__":
    main()