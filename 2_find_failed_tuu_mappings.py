#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
查找TUU映射失败的记录
分析哪些CODGEO无法映射到TUU，并生成详细报告
"""

import pandas as pd
import numpy as np
import os
from pathlib import Path
import time
from collections import defaultdict, Counter

def read_parquet_safe(file_path):
    """
    安全读取parquet文件，支持多种引擎和方法
    """
    print(f"正在读取: {file_path}")
    
    # 方法1: 尝试使用polars（最快）
    try:
        import polars as pl
        df_pl = pl.read_parquet(file_path)
        df = df_pl.to_pandas()
        print("✓ 使用polars成功读取")
        return df
    except Exception as e:
        print(f"polars读取失败: {e}")
    
    # 方法2: 尝试使用pandas默认引擎
    try:
        df = pd.read_parquet(file_path)
        print("✓ 使用pandas默认引擎成功读取")
        return df
    except Exception as e:
        print(f"pandas默认引擎读取失败: {e}")
    
    # 方法3: 尝试使用pyarrow引擎
    try:
        df = pd.read_parquet(file_path, engine='pyarrow')
        print("✓ 使用pyarrow引擎成功读取")
        return df
    except Exception as e:
        print(f"pyarrow引擎读取失败: {e}")
    
    raise Exception("所有parquet读取方法都失败了")

def read_excel_smart(file_path, sheet_name=None):
    """
    智能读取Excel文件，自动处理标题行和列名
    """
    print(f"正在读取Excel文件: {file_path}")
    if sheet_name:
        print(f"工作表: {sheet_name}")
    
    # 尝试不同的跳过行数
    for skip_rows in [0, 1, 2, 3]:
        try:
            if sheet_name:
                df = pd.read_excel(file_path, sheet_name=sheet_name, skiprows=skip_rows)
            else:
                df = pd.read_excel(file_path, skiprows=skip_rows)
            
            print(f"✓ 跳过前{skip_rows}行读取成功，数据形状: {df.shape}")
            
            # 智能检测和清理列名
            if len(df.columns) >= 2:
                # 检查是否有明显的列名行
                for idx in range(min(5, len(df))):
                    row = df.iloc[idx]
                    if any(str(val).lower() in ['codgeo', 'insee', 'tuu', 'tuu2020'] for val in row.values if pd.notna(val)):
                        print(f"在第{idx}行发现可能的列名")
                        # 使用这一行作为列名
                        new_columns = [str(val) if pd.notna(val) else f'col_{i}' for i, val in enumerate(row.values)]
                        df.columns = new_columns
                        df = df.iloc[idx+1:].reset_index(drop=True)
                        break
                
                # 如果按列名找不到，尝试按位置推断
                if not any('codgeo' in str(col).lower() or 'insee' in str(col).lower() for col in df.columns):
                    if len(df.columns) >= 2:
                        # 假设第一列是地理编码，最后一列是TUU
                        col_names = ['codgeo'] + [f'col_{i}' for i in range(1, len(df.columns)-1)] + ['tuu2020']
                        df.columns = col_names
                
                # 清理数据
                df = df.dropna(how='all')  # 删除全空行
                
                # 确保有codgeo和tuu2020列
                if 'codgeo' in df.columns and 'tuu2020' in df.columns:
                    df = df[['codgeo', 'tuu2020']].copy()
                    df = df.dropna(subset=['codgeo'])  # 删除codgeo为空的行
                    return df
                    
        except Exception as e:
            continue
    
    raise Exception("无法成功读取Excel文件")

def create_tuu_mapping_from_excel(aav_tuu_df):
    """
    从Excel文件创建TUU映射字典
    """
    if aav_tuu_df is None:
        return {}
    
    # 自动检测列名
    aav_tuu_columns = list(aav_tuu_df.columns)
    
    # 查找可能的连接字段
    possible_insee_cols = [col for col in aav_tuu_columns if any(keyword in col.lower() for keyword in ['insee', 'codgeo', 'code'])]
    possible_tuu_cols = [col for col in aav_tuu_columns if any(keyword in col.lower() for keyword in ['tuu', 'tuu2020'])]
    
    if not possible_insee_cols or not possible_tuu_cols:
        return {}
    
    insee_col = possible_insee_cols[0]
    tuu_col = possible_tuu_cols[0]
    
    # 创建映射字典
    mapping_data = aav_tuu_df[[insee_col, tuu_col]].dropna().copy()
    mapping_data[insee_col] = mapping_data[insee_col].astype(str)
    
    # 添加特殊规则
    tuu_mapping_dict = dict(zip(mapping_data[insee_col], mapping_data[tuu_col]))
    tuu_mapping_dict['75056'] = 8  # 巴黎地区特殊规则
    tuu_mapping_dict['99000'] = 9  # 跨境地区特殊规则（Transfrontalier）
    tuu_mapping_dict['13055'] = 1  # 马赛地区特殊规则
    tuu_mapping_dict['69123'] = 2  # 里昂地区特殊规则
    
    return tuu_mapping_dict

def analyze_failed_mappings(dataset_name, tuu_output_dir):
    """
    分析单个数据集的TUU映射失败情况
    """
    # 读取处理后的文件
    tuu_file = os.path.join(tuu_output_dir, f"{dataset_name}.trips.tuu.parquet")
    
    if not os.path.exists(tuu_file):
        return None
    
    try:
        df = read_parquet_safe(tuu_file)
        
        # 分析origine映射失败
        origine_failed = []
        if 'origine_codgeo' in df.columns and 'origine_tuu' in df.columns:
            failed_mask = df['origine_tuu'].isna()
            if failed_mask.any():
                failed_codgeos = df.loc[failed_mask, 'origine_codgeo'].dropna().unique()
                origine_failed = list(failed_codgeos)
        
        # 分析destination映射失败
        destination_failed = []
        if 'destination_codgeo' in df.columns and 'destination_tuu' in df.columns:
            failed_mask = df['destination_tuu'].isna()
            if failed_mask.any():
                failed_codgeos = df.loc[failed_mask, 'destination_codgeo'].dropna().unique()
                destination_failed = list(failed_codgeos)
        
        # 统计信息
        stats = {
            'dataset': dataset_name,
            'total_records': len(df),
            'origine_tuu_mapped': df['origine_tuu'].notna().sum() if 'origine_tuu' in df.columns else 0,
            'destination_tuu_mapped': df['destination_tuu'].notna().sum() if 'destination_tuu' in df.columns else 0,
            'origine_failed_codgeos': origine_failed,
            'destination_failed_codgeos': destination_failed,
            'origine_failed_count': len(origine_failed),
            'destination_failed_count': len(destination_failed)
        }
        
        return stats
        
    except Exception as e:
        print(f"❌ 分析数据集 {dataset_name} 失败: {e}")
        return None

def main():
    print("🔍 查找TUU映射失败的记录")
    print("=" * 80)
    
    # 设置路径
    tuu_output_dir = "/Users/fengzhonghui/Desktop/MOBIS/1002/tuu_mapping"
    aav_file = "/Users/fengzhonghui/Desktop/MOBIS/aav_uu.xlsx"
    output_dir = "/Users/fengzhonghui/Desktop/MOBIS/1002/failed_mappings_analysis"
    
    # 创建输出目录
    os.makedirs(output_dir, exist_ok=True)
    
    # 读取TUU映射文件
    print(f"\n📖 读取TUU映射文件: {aav_file}")
    tuu_mapping_dict = {'75056': 8, '99000': 9, '13055': 1, '69123': 2}  # 默认特殊规则
    
    if os.path.exists(aav_file):
        try:
            # 尝试读取Data工作表
            try:
                aav_tuu_df = read_excel_smart(aav_file, sheet_name='Data')
            except:
                # 如果Data工作表不存在，读取默认工作表
                aav_tuu_df = read_excel_smart(aav_file)
            
            tuu_mapping_dict = create_tuu_mapping_from_excel(aav_tuu_df)
            print(f"✓ 成功创建包含 {len(tuu_mapping_dict)} 个映射关系的TUU字典")
        except Exception as e:
            print(f"❌ 读取Excel文件失败: {e}")
            print("⚠️ 将仅使用特殊规则")
    else:
        print(f"❌ Excel文件不存在: {aav_file}")
        print("⚠️ 将仅使用特殊规则")
    
    # 获取所有已处理的数据集
    print(f"\n🔍 扫描TUU输出目录: {tuu_output_dir}")
    
    if not os.path.exists(tuu_output_dir):
        print(f"❌ TUU输出目录不存在: {tuu_output_dir}")
        return
    
    tuu_files = [f for f in os.listdir(tuu_output_dir) if f.endswith('.trips.tuu.parquet')]
    dataset_names = [f.replace('.trips.tuu.parquet', '') for f in tuu_files]
    dataset_names.sort()
    
    print(f"✓ 发现 {len(dataset_names)} 个已处理的数据集")
    
    # 分析每个数据集
    all_failed_codgeos = Counter()
    dataset_results = []
    
    for i, dataset_name in enumerate(dataset_names, 1):
        print(f"\n📊 进度: {i}/{len(dataset_names)} - 分析 {dataset_name}")
        
        result = analyze_failed_mappings(dataset_name, tuu_output_dir)
        if result:
            dataset_results.append(result)
            
            # 统计失败的CODGEO
            for codgeo in result['origine_failed_codgeos']:
                all_failed_codgeos[codgeo] += 1
            for codgeo in result['destination_failed_codgeos']:
                all_failed_codgeos[codgeo] += 1
            
            # 显示当前数据集的失败情况
            if result['origine_failed_count'] > 0 or result['destination_failed_count'] > 0:
                print(f"  ❌ 映射失败:")
                print(f"    origine失败: {result['origine_failed_count']} 个CODGEO")
                print(f"    destination失败: {result['destination_failed_count']} 个CODGEO")
            else:
                print(f"  ✅ 所有记录映射成功")
    
    # 生成详细报告
    print(f"\n{'='*80}")
    print(f"📋 生成详细分析报告")
    print(f"{'='*80}")
    
    # 1. 总体统计报告
    summary_file = os.path.join(output_dir, 'failed_mappings_summary.txt')
    with open(summary_file, 'w', encoding='utf-8') as f:
        f.write("TUU映射失败分析报告\n")
        f.write("=" * 50 + "\n\n")
        f.write(f"分析时间: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"分析数据集数量: {len(dataset_results)}\n\n")
        
        # 总体统计
        total_records = sum(r['total_records'] for r in dataset_results)
        total_origine_mapped = sum(r['origine_tuu_mapped'] for r in dataset_results)
        total_destination_mapped = sum(r['destination_tuu_mapped'] for r in dataset_results)
        
        f.write("总体统计:\n")
        f.write("-" * 30 + "\n")
        f.write(f"总记录数: {total_records:,}\n")
        f.write(f"origine_tuu映射成功: {total_origine_mapped:,}\n")
        f.write(f"destination_tuu映射成功: {total_destination_mapped:,}\n")
        f.write(f"origine_tuu映射失败: {total_records - total_origine_mapped:,}\n")
        f.write(f"destination_tuu映射失败: {total_records - total_destination_mapped:,}\n\n")
        
        # 最常见的失败CODGEO
        f.write("最常见的映射失败CODGEO (前20个):\n")
        f.write("-" * 40 + "\n")
        for codgeo, count in all_failed_codgeos.most_common(20):
            f.write(f"{codgeo}: {count} 次失败\n")
        f.write(f"\n总共有 {len(all_failed_codgeos)} 个不同的CODGEO映射失败\n\n")
        
        # 按数据集详细统计
        f.write("按数据集详细统计:\n")
        f.write("-" * 30 + "\n")
        for result in dataset_results:
            f.write(f"\n数据集: {result['dataset']}\n")
            f.write(f"  总记录数: {result['total_records']:,}\n")
            f.write(f"  origine_tuu映射成功: {result['origine_tuu_mapped']:,}\n")
            f.write(f"  destination_tuu映射成功: {result['destination_tuu_mapped']:,}\n")
            f.write(f"  origine失败CODGEO数量: {result['origine_failed_count']}\n")
            f.write(f"  destination失败CODGEO数量: {result['destination_failed_count']}\n")
            
            if result['origine_failed_codgeos']:
                f.write(f"  origine失败CODGEO: {', '.join(result['origine_failed_codgeos'][:10])}")
                if len(result['origine_failed_codgeos']) > 10:
                    f.write(f" ... (共{len(result['origine_failed_codgeos'])}个)")
                f.write("\n")
            
            if result['destination_failed_codgeos']:
                f.write(f"  destination失败CODGEO: {', '.join(result['destination_failed_codgeos'][:10])}")
                if len(result['destination_failed_codgeos']) > 10:
                    f.write(f" ... (共{len(result['destination_failed_codgeos'])}个)")
                f.write("\n")
    
    # 2. 失败CODGEO详细列表
    failed_codgeos_file = os.path.join(output_dir, 'failed_codgeos_detailed.csv')
    failed_data = []
    
    for codgeo, count in all_failed_codgeos.items():
        # 检查是否在映射字典中
        in_mapping = codgeo in tuu_mapping_dict
        tuu_value = tuu_mapping_dict.get(codgeo, 'N/A')
        
        # 找出哪些数据集包含这个失败的CODGEO
        datasets_with_failure = []
        for result in dataset_results:
            if codgeo in result['origine_failed_codgeos'] or codgeo in result['destination_failed_codgeos']:
                datasets_with_failure.append(result['dataset'])
        
        failed_data.append({
            'codgeo': codgeo,
            'failure_count': count,
            'in_tuu_mapping': in_mapping,
            'tuu_value': tuu_value,
            'datasets_count': len(datasets_with_failure),
            'datasets': '; '.join(datasets_with_failure[:5])  # 只显示前5个数据集
        })
    
    failed_df = pd.DataFrame(failed_data)
    failed_df = failed_df.sort_values('failure_count', ascending=False)
    failed_df.to_csv(failed_codgeos_file, index=False, encoding='utf-8')
    
    # 3. 数据集级别的详细报告
    dataset_report_file = os.path.join(output_dir, 'dataset_mapping_report.csv')
    dataset_report_data = []
    
    for result in dataset_results:
        dataset_report_data.append({
            'dataset': result['dataset'],
            'total_records': result['total_records'],
            'origine_tuu_mapped': result['origine_tuu_mapped'],
            'destination_tuu_mapped': result['destination_tuu_mapped'],
            'origine_mapping_rate': result['origine_tuu_mapped'] / result['total_records'] * 100,
            'destination_mapping_rate': result['destination_tuu_mapped'] / result['total_records'] * 100,
            'origine_failed_count': result['origine_failed_count'],
            'destination_failed_count': result['destination_failed_count'],
            'unique_failed_codgeos': len(set(result['origine_failed_codgeos'] + result['destination_failed_codgeos']))
        })
    
    dataset_df = pd.DataFrame(dataset_report_data)
    dataset_df = dataset_df.sort_values('unique_failed_codgeos', ascending=False)
    dataset_df.to_csv(dataset_report_file, index=False, encoding='utf-8')
    
    # 输出结果
    print(f"✅ 分析完成！")
    print(f"📁 输出文件:")
    print(f"  📄 总体报告: {summary_file}")
    print(f"  📊 失败CODGEO详情: {failed_codgeos_file}")
    print(f"  📈 数据集报告: {dataset_report_file}")
    
    print(f"\n📊 快速统计:")
    print(f"  总共发现 {len(all_failed_codgeos)} 个不同的失败CODGEO")
    print(f"  最常见的失败CODGEO:")
    for codgeo, count in all_failed_codgeos.most_common(5):
        in_mapping = "✓" if codgeo in tuu_mapping_dict else "✗"
        print(f"    {codgeo}: {count} 次失败 {in_mapping}")

if __name__ == "__main__":
    main()