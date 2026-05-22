import pandas as pd
import os
from pathlib import Path
import glob
import pyarrow.parquet as pq
import pyarrow as pa

def merge_tuu_home_to_trips_fixed():
    """
    修复后的合并脚本：统一household_id数据类型为整数
    """
    
    # 文件路径
    target_file = "/Users/fengzhonghui/Desktop/MOBIS/1002/trips_household/all.household.trips.parquet"
    tuu_home_dir = "/Users/fengzhonghui/Desktop/MOBIS/1002/tuu_home_mapping_all"
    output_file = "/Users/fengzhonghui/Desktop/MOBIS/1002/trips_household/all.household.trips.with_tuu_home.parquet"
    
    print("开始合并TUU_HOME数据（修复版本）...")
    print("=" * 60)
    
    # 检查文件存在性
    if not os.path.exists(target_file):
        print(f"错误：目标文件不存在 - {target_file}")
        return
    
    if not os.path.exists(tuu_home_dir):
        print(f"错误：TUU_HOME目录不存在 - {tuu_home_dir}")
        return
    
    try:
        # 读取目标文件
        print(f"读取目标文件: {target_file}")
        table = pq.read_table(target_file)
        schema = table.schema
        new_columns = []
        
        for i, field in enumerate(schema):
            column = table.column(i)
            if pa.types.is_dictionary(field.type):
                print(f"转换字典列: {field.name}")
                column = pa.compute.cast(column, pa.string())
            new_columns.append(column)
        
        new_schema = pa.schema([(field.name, new_columns[i].type) for i, field in enumerate(schema)])
        table = pa.table(new_columns, schema=new_schema)
        trips_df = table.to_pandas()
        
        print(f"目标文件行数: {len(trips_df):,}")
        print(f"目标文件列数: {len(trips_df.columns)}")
        
        # 检查必要的列
        required_cols = ['region', 'household_id']
        missing_cols = [col for col in required_cols if col not in trips_df.columns]
        
        if missing_cols:
            print(f"错误：目标文件中未找到必要的列: {missing_cols}")
            return
        
        # 🔧 修复：将household_id转换为整数类型
        print(f"原始household_id类型: {trips_df['household_id'].dtype}")
        trips_df['household_id'] = trips_df['household_id'].astype(int)
        print(f"修复后household_id类型: {trips_df['household_id'].dtype}")
        
        # 创建合并键
        trips_df['merge_key'] = trips_df['region'].astype(str) + '_' + trips_df['household_id'].astype(str)
        print(f"目标文件中merge_key唯一值数量: {trips_df['merge_key'].nunique():,}")
        print(f"目标文件merge_key样本: {list(trips_df['merge_key'].head(5))}")
        
        # 获取所有TUU_HOME文件
        tuu_files = glob.glob(os.path.join(tuu_home_dir, "*.households.tuu_home.parquet"))
        print(f"\n找到 {len(tuu_files)} 个TUU_HOME文件")
        
        if not tuu_files:
            print("错误：未找到任何TUU_HOME文件")
            return
        
        # 合并所有TUU_HOME数据
        all_tuu_data = []
        successful_files = 0
        failed_files = 0
        
        for tuu_file in tuu_files:
            try:
                # 从文件名提取数据集名称作为region
                filename = os.path.basename(tuu_file)
                region = filename.replace('.households.tuu_home.parquet', '')
                
                print(f"处理文件: {region}")
                
                # 读取TUU_HOME文件
                tuu_df = pd.read_parquet(tuu_file)
                
                # 检查必要的列
                tuu_required_cols = ['household_id', 'tuu_home']
                tuu_missing_cols = [col for col in tuu_required_cols if col not in tuu_df.columns]
                
                if tuu_missing_cols:
                    print(f"  警告：{region} 中未找到必要的列: {tuu_missing_cols}")
                    failed_files += 1
                    continue
                
                # 添加region列
                tuu_df['region'] = region
                
                # 🔧 确保household_id为整数类型
                tuu_df['household_id'] = tuu_df['household_id'].astype(int)
                
                # 创建合并键：region + household_id（都是整数）
                tuu_df['merge_key'] = tuu_df['region'].astype(str) + '_' + tuu_df['household_id'].astype(str)
                
                # 选择需要的列
                tuu_subset = tuu_df[['merge_key', 'tuu_home']].copy()
                tuu_subset['dataset'] = region
                
                print(f"  - 行数: {len(tuu_subset):,}")
                print(f"  - merge_key唯一值: {tuu_subset['merge_key'].nunique():,}")
                print(f"  - tuu_home非空值: {tuu_subset['tuu_home'].notna().sum():,}")
                print(f"  - merge_key样本: {list(tuu_subset['merge_key'].head(3))}")
                
                all_tuu_data.append(tuu_subset)
                successful_files += 1
                
            except Exception as e:
                print(f"  错误：处理 {os.path.basename(tuu_file)} 时出错 - {e}")
                failed_files += 1
        
        print(f"\n成功处理: {successful_files} 个文件")
        print(f"失败处理: {failed_files} 个文件")
        
        if not all_tuu_data:
            print("错误：没有成功读取任何TUU_HOME数据")
            return
        
        # 合并所有TUU数据
        print("\n合并所有TUU_HOME数据...")
        combined_tuu_df = pd.concat(all_tuu_data, ignore_index=True)
        print(f"合并后TUU数据行数: {len(combined_tuu_df):,}")
        print(f"合并后merge_key唯一值: {combined_tuu_df['merge_key'].nunique():,}")
        print(f"TUU数据merge_key样本: {list(combined_tuu_df['merge_key'].head(5))}")
        
        # 检查重复的merge_key
        duplicated_keys = combined_tuu_df[combined_tuu_df.duplicated('merge_key', keep=False)]
        if len(duplicated_keys) > 0:
            print(f"\n警告：发现 {len(duplicated_keys)} 个重复的merge_key")
            combined_tuu_df = combined_tuu_df.drop_duplicates('merge_key', keep='first')
            print(f"去重后TUU数据行数: {len(combined_tuu_df):,}")
        
        # 🔍 预检查匹配情况
        target_keys_set = set(trips_df['merge_key'])
        tuu_keys_set = set(combined_tuu_df['merge_key'])
        intersection = target_keys_set.intersection(tuu_keys_set)
        
        print(f"\n预检查匹配情况:")
        print(f"  - 目标文件唯一merge_key: {len(target_keys_set):,}")
        print(f"  - TUU文件唯一merge_key: {len(tuu_keys_set):,}")
        print(f"  - 预期匹配数量: {len(intersection):,}")
        
        if len(intersection) > 0:
            print(f"  - 匹配样本: {list(intersection)[:5]}")
        
        # 执行合并
        print("\n执行左连接合并...")
        merged_df = trips_df.merge(
            combined_tuu_df[['merge_key', 'tuu_home']], 
            on='merge_key', 
            how='left'
        )
        
        # 删除临时的merge_key列
        merged_df = merged_df.drop('merge_key', axis=1)
        
        print(f"合并后数据行数: {len(merged_df):,}")
        print(f"合并后数据列数: {len(merged_df.columns)}")
        
        # 统计合并结果
        tuu_home_not_null = merged_df['tuu_home'].notna().sum()
        tuu_home_null = merged_df['tuu_home'].isna().sum()
        
        print(f"\n✅ 合并结果统计:")
        print(f"  - 成功匹配到tuu_home的行数: {tuu_home_not_null:,} ({tuu_home_not_null/len(merged_df)*100:.1f}%)")
        print(f"  - 未匹配到tuu_home的行数: {tuu_home_null:,} ({tuu_home_null/len(merged_df)*100:.1f}%)")
        
        if tuu_home_not_null > 0:
            print(f"\ntuu_home列的取值分布:")
            tuu_home_counts = merged_df['tuu_home'].value_counts()
            print(tuu_home_counts.head(10))
        
        # 保存结果
        print(f"\n保存合并结果到: {output_file}")
        merged_df.to_parquet(output_file, index=False)
        
        return output_file
        
    except Exception as e:
        print(f"错误：{e}")
        import traceback
        traceback.print_exc()
        return None

if __name__ == "__main__":
    result = merge_tuu_home_to_trips_fixed()
    if result:
        print(f"\n🎉 合并成功完成，输出文件: {result}")
    else:
        print("\n❌ 合并失败")