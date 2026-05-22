import polars as pl
import os
from pathlib import Path
import gc
from datetime import datetime

def main():
    print(f"开始合并脚本 - {datetime.now()}")
    
    # 文件路径
    trips_file = "/Users/fengzhonghui/Desktop/MOBIS/1002/trips_household/all.household.trips.parquet"
    mobisurvstd_dir = "/Users/fengzhonghui/Desktop/NewStd"
    output_file = "/Users/fengzhonghui/Desktop/MOBIS/1002/trips_household/all.household.trips.with_persons.parquet"
    
    # 1. 读取主要的trips数据
    print("正在读取all.household.trips.parquet...")
    trips_df = pl.read_parquet(trips_file)
    print(f"trips数据形状: {trips_df.shape}")
    print(f"trips数据列数: {len(trips_df.columns)}")
    
    # 显示trips数据中的关键列
    key_columns = ['trip_id', 'person_id', 'region', 'region_person_id']
    available_key_columns = [col for col in key_columns if col in trips_df.columns]
    print(f"可用的关键列: {available_key_columns}")
    
    # 2. 查找所有persons.parquet文件
    print("\n正在查找persons.parquet文件...")
    persons_files = []
    for root, dirs, files in os.walk(mobisurvstd_dir):
        if 'persons.parquet' in files:
            file_path = os.path.join(root, 'persons.parquet')
            # 从路径中提取region名称
            region_name = os.path.basename(root)
            persons_files.append((region_name, file_path))
    
    print(f"找到 {len(persons_files)} 个persons.parquet文件")
    
    # 3. 读取并合并所有persons数据
    print("\n正在读取和合并persons数据...")
    all_persons_dfs = []
    
    # 首先收集所有列信息以统一数据结构
    all_columns = set()
    column_types = {}
    
    # 第一遍：收集所有列信息
    print("第一遍扫描：收集列信息...")
    for region_name, file_path in persons_files:
        try:
            persons_df = pl.read_parquet(file_path)
            for col in persons_df.columns:
                all_columns.add(col)
                # 将所有结构体类型转换为字符串类型以避免冲突
                if persons_df[col].dtype == pl.Struct:
                    column_types[col] = pl.Utf8
                elif col not in column_types:
                    column_types[col] = persons_df[col].dtype
        except Exception as e:
            print(f"  - 错误扫描 {region_name}: {e}")
            continue
    
    print(f"发现总共 {len(all_columns)} 个不同的列")
    
    # 第二遍：统一数据结构并处理
    for region_name, file_path in persons_files:
        try:
            print(f"正在处理: {region_name}")
            persons_df = pl.read_parquet(file_path)
            
            # 转换结构体列为字符串
            for col in persons_df.columns:
                if persons_df[col].dtype == pl.Struct:
                    persons_df = persons_df.with_columns(
                        pl.col(col).cast(pl.Utf8).alias(col)
                    )
            
            # 添加缺失的列（用null填充）
            for col in all_columns:
                if col not in persons_df.columns:
                    persons_df = persons_df.with_columns(
                        pl.lit(None).cast(column_types[col]).alias(col)
                    )
            
            # 确保列顺序一致
            persons_df = persons_df.select(sorted(all_columns))
            
            # 添加region列
            persons_df = persons_df.with_columns(
                pl.lit(region_name).alias("region")
            )
            
            # 为persons列添加前缀以避免列名冲突（除了合并键）
            merge_keys = ['person_id', 'region']
            renamed_columns = []
            
            for col in persons_df.columns:
                if col in merge_keys:
                    renamed_columns.append(col)
                else:
                    renamed_columns.append(f"person_{col}")
            
            persons_df = persons_df.select([
                pl.col(old_name).alias(new_name) 
                for old_name, new_name in zip(persons_df.columns, renamed_columns)
            ])
            
            all_persons_dfs.append(persons_df)
            print(f"  - {region_name}: {persons_df.shape[0]} 行, {persons_df.shape[1]} 列")
            
        except Exception as e:
            print(f"  - 错误处理 {region_name}: {e}")
            continue
    
    # 合并所有persons数据
    print("\n正在合并所有persons数据...")
    combined_persons_df = pl.concat(all_persons_dfs, how="vertical")
    print(f"合并后的persons数据形状: {combined_persons_df.shape}")
    
    # 检查合并键的唯一性
    print("\n检查合并键的唯一性...")
    unique_keys = combined_persons_df.select(['region', 'person_id']).n_unique()
    total_rows = combined_persons_df.shape[0]
    print(f"唯一的(region, person_id)组合: {unique_keys}")
    print(f"总行数: {total_rows}")
    print(f"是否有重复: {'是' if unique_keys < total_rows else '否'}")
    
    # 4. 执行左连接
    print("\n正在执行左连接...")
    print("连接前trips数据列数:", len(trips_df.columns))
    print("连接前persons数据列数:", len(combined_persons_df.columns))
    
    # 执行左连接
    merged_df = trips_df.join(
        combined_persons_df,
        on=['region', 'person_id'],
        how='left'
    )
    
    print(f"连接后数据形状: {merged_df.shape}")
    print(f"连接后数据列数: {len(merged_df.columns)}")
    
    # 5. 检查连接结果
    print("\n检查连接结果...")
    total_trips = trips_df.shape[0]
    matched_trips = merged_df.filter(pl.col("person_id").is_not_null()).shape[0]
    print(f"总trips数: {total_trips}")
    print(f"成功匹配的trips数: {matched_trips}")
    print(f"匹配率: {matched_trips/total_trips*100:.2f}%")

    
    # 6. 保存结果
    print(f"\n正在保存到: {output_file}")
    
    # 确保输出目录存在
    output_dir = os.path.dirname(output_file)
    os.makedirs(output_dir, exist_ok=True)
    
    # 保存为parquet格式
    merged_df.write_parquet(output_file)
    print("保存完成!")
    
    # 7. 生成合并报告
    report_file = output_file.replace('.parquet', '_merge_report.txt')
    with open(report_file, 'w', encoding='utf-8') as f:
        f.write(f"合并报告 - {datetime.now()}\n")
        f.write("="*50 + "\n\n")
        f.write(f"输入文件:\n")
        f.write(f"  - trips文件: {trips_file}\n")
        f.write(f"  - persons目录: {mobisurvstd_dir}\n")
        f.write(f"  - 找到persons文件数: {len(persons_files)}\n\n")
        f.write(f"数据统计:\n")
        f.write(f"  - 原始trips数: {total_trips:,}\n")
        f.write(f"  - 成功匹配trips数: {matched_trips:,}\n")
        f.write(f"  - 匹配率: {matched_trips/total_trips*100:.2f}%\n")
        f.write(f"  - 最终数据形状: {merged_df.shape}\n")
        f.write(f"  - 最终列数: {len(merged_df.columns)}\n\n")
        f.write(f"输出文件: {output_file}\n")
    
    print(f"合并报告已保存到: {report_file}")
    print("\n合并完成！")
    
    # 清理内存
    del trips_df, combined_persons_df, merged_df, all_persons_dfs
    gc.collect()
    
    print(f"\n合并完成! - {datetime.now()}")

if __name__ == "__main__":
    main()