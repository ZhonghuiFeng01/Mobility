#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Calculate Daily Average Travel Time per Person by Travel Purpose
计算每日每个出行者按出行目的分组的平均交通时间 (h/人·天)

Modified: Generate single CSV with one row per person including all purpose columns,
          overall daily travel time, demographic variables, tuu_home and reference_person_link
修改：生成单一CSV文件，每人一行包含所有目的时间列、总体每日出行时间、社会人口统计学变量、tuu_home和reference_person_link

Input: "/Users/fengzhonghui/Desktop/MOBIS/1002/1029/all.household.trips.with_persons.with_tuu_home.parquet"
Output: /Users/fengzhonghui/Desktop/MOBIS/1002/1029
"""

import polars as pl
import pandas as pd
from pathlib import Path
import os
from datetime import datetime
import numpy as np
from typing import Dict, List, Tuple
import psutil
import gc

# 编码规则定义
def encode_education_level(education_value):
    """
    编码education_level变量
    no_studies/no_diploma = 1
    primary = 2
    secondary:no_bac = 3
    secondary:bac = 4
    higher:at_most_bac+2 = 5
    higher:at_least_bac+3 = 6
    unknown/missing = 0
    """
    if pd.isna(education_value) or education_value is None:
        return int(0)  # 明确返回int类型
    
    education_str = str(education_value).lower().strip()
    
    if 'no_studies' in education_str or 'no_diploma' in education_str:
        return int(1)
    elif education_str == 'primary':
        return int(2)
    elif 'secondary' in education_str and 'no_bac' in education_str:
        return int(3)
    elif 'secondary' in education_str and 'bac' in education_str and 'no_bac' not in education_str:
        return int(4)
    elif 'higher' in education_str and ('at_most_bac+2' in education_str or 'bac+2' in education_str):
        return int(5)
    elif 'higher' in education_str and ('at_least_bac+3' in education_str or 'bac+3' in education_str):
        return int(6)
    else:
        # 如果无法匹配，返回0表示未知
        return int(0)

def encode_household_type(household_value):
    """
    编码household_type变量
    single:man = 1
    single:woman = 2
    couple:no_child = 3
    couple:children = 4
    singleparent:father = 5
    singleparent:mother = 6
    other = 7
    unknown/missing = 0
    """
    if pd.isna(household_value) or household_value is None:
        return int(0)  # 明确返回int类型
    
    household_str = str(household_value).lower().strip()
    
    if 'single' in household_str and 'woman' in household_str:
        return int(2)
    elif 'single' in household_str and 'man' in household_str:
        return int(1)   
    elif 'couple' in household_str and 'no_child' in household_str:
        return int(3)
    elif 'couple' in household_str and 'children' in household_str:
        return int(4)
    elif 'singleparent' in household_str and 'father' in household_str:
        return int(5)
    elif 'singleparent' in household_str and 'mother' in household_str:
        return int(6)
    elif household_str == 'other':
        return int(7)
    else:
        # 如果无法匹配，返回0表示未知
        return int(0)

def encode_woman(woman_value):
    """
    编码woman变量
    true/True/1 = 1
    false/False/0 = 0
    unknown/missing = 2
    """
    if pd.isna(woman_value) or woman_value is None:
        return int(2)  # 缺失值编码为2
    
    # 处理布尔值
    if isinstance(woman_value, bool):
        return int(1) if woman_value else int(0)
    
    # 处理字符串
    woman_str = str(woman_value).lower().strip()
    
    if woman_str in ['true', '1', 'yes', 'y']:
        return int(1)
    elif woman_str in ['false', '0', 'no', 'n']:
        return int(0)
    else:
        # 如果无法匹配，返回2表示未知
        return int(2)

def encode_reference_person_link(reference_value):
    """
    编码reference_person_link变量
    reference_person = 1
    spouse = 2
    child = 3
    roommate_or_tenant = 4
    other:relative = 5
    other:non_relative = 6
    unknown/missing = 0
    """
    if pd.isna(reference_value) or reference_value is None:
        return int(0)  # 明确返回int类型
    
    reference_str = str(reference_value).lower().strip()
    
    if reference_str == 'reference_person':
        return int(1)
    elif reference_str == 'spouse':
        return int(2)
    elif reference_str == 'child':
        return int(3)
    elif reference_str == 'roommate_or_tenant':
        return int(4)
    elif reference_str == 'other:relative':
        return int(5)
    elif reference_str == 'other:non_relative':
        return int(6)
    else:
        # 如果无法匹配，返回0表示未知
        return int(0)

def encode_trips_weekday(weekday_value):
    """
    编码trips_weekday变量
    monday = 1
    tuesday = 2
    wednesday = 3
    thursday = 4
    friday = 5
    saturday = 6
    sunday = 7
    unknown/missing = 0
    """
    if pd.isna(weekday_value) or weekday_value is None:
        return int(0)  # 明确返回int类型
    
    weekday_str = str(weekday_value).lower().strip()
    
    if weekday_str == 'monday':
        return int(1)
    elif weekday_str == 'tuesday':
        return int(2)
    elif weekday_str == 'wednesday':
        return int(3)
    elif weekday_str == 'thursday':
        return int(4)
    elif weekday_str == 'friday':
        return int(5)
    elif weekday_str == 'saturday':
        return int(6)
    elif weekday_str == 'sunday':
        return int(7)
    else:
        # 如果无法匹配，返回0表示未知
        return int(0)

def encode_reference_person_link(reference_value):
    """
    编码reference_person_link变量
    reference_person = 1
    spouse = 2
    child = 3
    roommate_or_tenant = 4
    other:relative = 5
    other:non_relative = 6
    unknown/missing = 0
    """
    if pd.isna(reference_value) or reference_value is None:
        return int(0)  # 明确返回int类型
    
    reference_str = str(reference_value).lower().strip()
    
    if reference_str == 'reference_person':
        return int(1)
    elif reference_str == 'spouse':
        return int(2)
    elif reference_str == 'child':
        return int(3)
    elif reference_str == 'roommate_or_tenant':
        return int(4)
    elif reference_str == 'other:relative':
        return int(5)
    elif reference_str == 'other:non_relative':
        return int(6)
    else:
        # 如果无法匹配，返回0表示未知
        return int(0)

def apply_encoding_rules(df: pl.DataFrame) -> pl.DataFrame:
    """
    应用编码规则到DataFrame
    """
    print("🔢 Applying encoding rules to demographic variables...")
    
    # 应用education_level编码（修正列名）
    if 'person_education_level' in df.columns:
        print("  📚 Encoding person_education_level...")
        df = df.with_columns(
            pl.col('person_education_level').map_elements(
                encode_education_level, return_dtype=pl.Int64
            ).fill_null(0).alias('person_education_level_encoded')
        )
        # 替换原列
        df = df.drop('person_education_level').rename({'person_education_level_encoded': 'person_education_level'})
    
    # 应用household_type编码（这个没有person_前缀）
    if 'household_type' in df.columns:
        print("  🏠 Encoding household_type...")
        df = df.with_columns(
            pl.col('household_type').map_elements(
                encode_household_type, return_dtype=pl.Int64
            ).fill_null(0).alias('household_type_encoded')
        )
        # 替换原列
        df = df.drop('household_type').rename({'household_type_encoded': 'household_type'})
    
    # 应用woman编码（直接使用person_woman列）
    if 'person_woman' in df.columns:
        print("  👩 Encoding person_woman...")
        df = df.with_columns(
            pl.col('person_woman').map_elements(
                encode_woman, return_dtype=pl.Int64
            ).fill_null(2).alias('person_woman_encoded')
        )
        # 替换原列
        df = df.drop('person_woman').rename({'person_woman_encoded': 'person_woman'})
    
    # 应用trips_weekday编码
    if 'trips_weekday' in df.columns:
        print("  📅 Encoding trips_weekday...")
        df = df.with_columns(
            pl.col('trips_weekday').map_elements(
                encode_trips_weekday, return_dtype=pl.Int64
            ).fill_null(0).alias('trips_weekday_encoded')
        )
        # 替换原列
        df = df.drop('trips_weekday').rename({'trips_weekday_encoded': 'trips_weekday'})
    
    # 应用reference_person_link编码
    if 'person_reference_person_link' in df.columns:
        print("  👥 Encoding person_reference_person_link...")
        df = df.with_columns(
            pl.col('person_reference_person_link').map_elements(
                encode_reference_person_link, return_dtype=pl.Int64
            ).fill_null(0).alias('person_reference_person_link_encoded')
        )
        # 替换原列
        df = df.drop('person_reference_person_link').rename({'person_reference_person_link_encoded': 'person_reference_person_link'})
    
    # 为 travel_purpose 恢复数值编码（新增 travel_purpose_code，不替换原列）
    if 'travel_purpose' in df.columns:
        print("  🎯 Encoding travel_purpose -> travel_purpose_code...")
        purpose_map = {
            'work': 1, 'education': 2, 'escort': 3,
            'shopping': 4, 'leisure': 5, 'task': 6, 'other': 7
        }
        df = df.with_columns(
            pl.col('travel_purpose').map_elements(
                lambda v: purpose_map.get(str(v).lower().strip() if v is not None else '', 0),
                return_dtype=pl.Int64
            ).alias('travel_purpose_code')
        )
    
    # 为 tuu_home 恢复数值编码（按字典序稳定映射，新增 tuu_home_code，不替换原列）
    if 'tuu_home' in df.columns:
        print("  🏡 Encoding tuu_home -> tuu_home_code...")
        vals = [str(v).strip() for v in df['tuu_home'].drop_nulls().unique().to_list()]
        vals = sorted(set(vals))
        mapping = {v: i + 1 for i, v in enumerate(vals)}  # 从1开始编码，未知=0
        df = df.with_columns(
            pl.col('tuu_home').map_elements(
                lambda v: mapping.get(str(v).strip() if v is not None else '', 0),
                return_dtype=pl.Int64
            ).alias('tuu_home_code')
        )
    
    return df

def check_data_structure(df_sample: pl.DataFrame) -> Dict:
    """
    Check if the data has the required columns for daily travel time calculation
    检查数据是否包含计算每日出行时间所需的列
    
    Returns:
        Dict: Dictionary with success status, columns found, key columns, and sample size
    返回：
        Dict：包含成功状态、发现的列、关键列和样本大小的字典
    """
    try:
        # Look for key columns
        key_columns = {
            'person_id': [col for col in df_sample.columns if col.lower() == 'region_person_id'],
            'trip_date': [col for col in df_sample.columns if col.lower() == 'trip_date'],
            'travel_time': [col for col in df_sample.columns if col.lower() == 'travel_time'],
            'sample_weight': [col for col in df_sample.columns if col.lower() == 'sample_weight'],
            'trip_purpose': [col for col in df_sample.columns if col.lower() == 'travel_purpose'],
            'main_mode_group': [col for col in df_sample.columns if col.lower() == 'main_mode_group'],
            # Add demographic variables - 更新为正确的列名（有person_前缀）
            'demographic_vars': {
                'age': 'person_age' if 'person_age' in df_sample.columns else None,
                'education_level': 'person_education_level' if 'person_education_level' in df_sample.columns else None,
                'pcs_group_code': 'person_pcs_group_code' if 'person_pcs_group_code' in df_sample.columns else None,
                'household_type': 'household_type' if 'household_type' in df_sample.columns else None,
                'woman': 'person_woman' if 'person_woman' in df_sample.columns else None
            },
            # Add new variables: tuu_home, reference_person_link, household_id, income bounds, INSEE codes
            'additional_vars': {
                'tuu_home': 'tuu_home' if 'tuu_home' in df_sample.columns else None,
                'reference_person_link': 'person_reference_person_link' if 'person_reference_person_link' in df_sample.columns else None,
                'household_id': 'household_id' if 'household_id' in df_sample.columns else None,
                'income_lower_bound': 'income_lower_bound' if 'income_lower_bound' in df_sample.columns else None,
                'income_upper_bound': 'income_upper_bound' if 'income_upper_bound' in df_sample.columns else None,
                'person_work_insee': 'person_work_insee' if 'person_work_insee' in df_sample.columns else None,
                'home_insee': 'home_insee' if 'home_insee' in df_sample.columns else ('person_home_insee' if 'person_home_insee' in df_sample.columns else None),
                'home_dens_pop': 'home_dens_pop' if 'home_dens_pop' in df_sample.columns else None,
                'work_dens_pop': 'work_dens_pop' if 'work_dens_pop' in df_sample.columns else None,
                'trip_weekday': 'trip_weekday' if 'trip_weekday' in df_sample.columns else None
            }
        }
        
        print("\n🔍 Key columns found:")
        for category, columns in key_columns.items():
            if category == 'demographic_vars':
                print(f"  {category}:")
                for var_name, var_col in columns.items():
                    status = "✅" if var_col else "❌"
                    print(f"    {status} {var_name}: {var_col if var_col else 'Not found'}")
            elif category == 'additional_vars':
                print(f"  {category}:")
                for var_name, var_col in columns.items():
                    status = "✅" if var_col else "❌"
                    print(f"    {status} {var_name}: {var_col if var_col else 'Not found'}")
            elif columns:
                print(f"  {category}: {columns}")
            else:
                print(f"  {category}: Not found")
        
        # 动态查找性别列
        for col in df_sample.columns:
            if 'woman' in col.lower() or 'gender' in col.lower() or 'sex' in col.lower():
                key_columns['demographic_vars']['woman'] = col
                break
        
        print("\n🔍 Key columns found:")
        for category, columns in key_columns.items():
            if category == 'demographic_vars':
                print(f"  {category}:")
                for var_name, var_col in columns.items():
                    status = "✅" if var_col else "❌"
                    print(f"    {status} {var_name}: {var_col if var_col else 'Not found'}")
            elif category == 'additional_vars':
                print(f"  {category}:")
                for var_name, var_col in columns.items():
                    status = "✅" if var_col else "❌"
                    print(f"    {status} {var_name}: {var_col if var_col else 'Not found'}")
            elif columns:
                print(f"  {category}: {columns}")
            else:
                print(f"  {category}: Not found")
        
        # Check travel_purpose values if found
        if key_columns['trip_purpose']:
            purpose_col = key_columns['trip_purpose'][0]
            purpose_values = df_sample[purpose_col].unique().to_list()
            print(f"\n📋 Travel purpose values in {purpose_col}:")
            for i, purpose in enumerate(sorted([str(p) for p in purpose_values if p is not None]), 1):
                print(f"  {i}. {purpose}")
        
        return {
            'success': True,
            'columns': df_sample.columns,
            'key_columns': key_columns,
            'sample_size': len(df_sample)
        }
        
    except Exception as e:
        print(f"❌ Error checking data structure: {e}")
        return {'success': False, 'error': str(e)}

def extract_base_person_id(region_person_id: str) -> str:
    """
    Extract base person ID from region_person_id (remove suffix like _2, _3)
    """
    if pd.isna(region_person_id) or region_person_id is None:
        return None
    
    # Split by underscore and take first two parts (region and person_id)
    parts = str(region_person_id).split('_')
    if len(parts) >= 2:
        return f"{parts[0]}_{parts[1]}"
    else:
        return str(region_person_id)

def extract_survey_label(base_person_id: str) -> str:
    """
    从 base_person_id 的第一段解析出“城市名+年份”的标签，例如：
    - 'Grenoble2010_7473' -> 'Grenoble2010'
    - 'Saint-Quentin-en-Yvelines 2010_1741' -> 'Saint-Quentin-en-Yvelines2010'
    - 'EGT2010_24131' -> 'EGT2010'
    如果未能解析到年份，则返回去空格的第一段。
    """
    if base_person_id is None or pd.isna(base_person_id):
        return None
    first_part = str(base_person_id).split('_')[0]
    import re
    m = re.match(r'^(.*?)(\d{4})$', first_part.strip())
    if m:
        region = m.group(1).strip().replace(' ', '')
        year = m.group(2)
        return f"{region}{year}"
    else:
        return first_part.replace(' ', '')

def extract_survey_year(base_person_id: str) -> int:
    """
    从 base_person_id 提取年份（假定格式为 REGION_YEAR 或包含年份的第二段）
    返回年份（Int），无法解析返回 None
    """
    if base_person_id is None or pd.isna(base_person_id):
        return None
    parts = str(base_person_id).split('_')
    if len(parts) >= 2:
        candidate = ''.join([c for c in parts[1] if c.isdigit()])
        if len(candidate) == 4:
            try:
                return int(candidate)
            except Exception:
                return None
    return None

def calculate_comprehensive_travel_time_per_person(df: pl.DataFrame, key_columns: Dict) -> pl.DataFrame:
    """
    Calculate comprehensive travel time data per person including:
    - Overall daily travel time
    - Travel time by each purpose
    - Demographic variables
    - tuu_home and reference_person_link
    All in one row per person format
    """
    print("⏱️ Calculating comprehensive travel time per person...")
    
    # Find the correct column names
    travel_time_col = None
    weight_col = None
    region_person_col = None
    trip_date_col = None
    purpose_col = None
    mode_col = None
    
    # Look for columns
    for col in df.columns:
        if 'travel_time' in col.lower():
            travel_time_col = col
        elif 'sample_weight' in col.lower():
            weight_col = col
        elif 'region_person_id' in col.lower():
            region_person_col = col
        elif 'trip_date' in col.lower():
            trip_date_col = col
        elif 'travel_purpose' in col.lower():
            purpose_col = col
        elif 'main_mode_group' in col.lower():
            mode_col = col
            
    # 优先使用原始purpose文本列作为分组与透视的维度（不使用编码）
    purpose_text_col = next((c for c in df.columns if c.lower() == 'travel_purpose'), None)
    if purpose_text_col:
        purpose_col = purpose_text_col

    # 新增：检测 trip_id 列（用于唯一趟次计数）
    trip_id_col = next((c for c in df.columns if c.lower() == 'trip_id'), None)
    if trip_id_col:
        print(f"  Trip ID: {trip_id_col} (will count unique trips per day)")
    else:
        print("  Trip ID: Not found (daily unique trips fallback to row count)")
    
    if not travel_time_col:
        raise ValueError("Travel time column not found")
    if not region_person_col:
        raise ValueError("region_person_id column not found")
    if not trip_date_col:
        raise ValueError("trip_date column not found")
    if not purpose_col:
        raise ValueError("travel_purpose column not found")
    
    # Get demographic variables and additional variables
    available_demo_vars = key_columns.get('demographic_vars', {})
    available_additional_vars = key_columns.get('additional_vars', {})
    
    # Detect distance column (prefer explicit name 'trip_travel_distance_km')
    distance_col = None
    for col in df.columns:
        if col.lower() == 'trip_travel_distance_km' or ('distance' in col.lower() and 'km' in col.lower()):
            distance_col = col
            break

    print(f"Using columns:")
    print(f"  Travel time: {travel_time_col}")
    print(f"  Travel purpose: {purpose_col}")
    print(f"  Main mode group: {mode_col if mode_col else 'Not found'}")
    print(f"  Weight: {weight_col if weight_col else 'None (using weight=1)'}")
    print(f"  Region Person ID: {region_person_col}")
    print(f"  Trip Date: {trip_date_col}")
    print(f"  Travel distance: {distance_col if distance_col else 'Not found'}")
    print(f"  Demographic variables: {list(available_demo_vars.keys())}")
    print(f"  Additional variables: {list(available_additional_vars.keys())}")
    
    # Filter out null values
    df_clean = df.filter(
        pl.col(travel_time_col).is_not_null() &
        pl.col(region_person_col).is_not_null() &
        pl.col(trip_date_col).is_not_null() &
        pl.col(purpose_col).is_not_null()
    )
    # 取消>999分钟过滤
    
    # Extract base person ID (remove suffixes like _2, _3)
    print("Extracting base person ID from region_person_id (removing suffixes)")
    df_clean = df_clean.with_columns(
        pl.col(region_person_col).map_elements(
            extract_base_person_id, return_dtype=pl.Utf8
        ).alias('base_person_id')
    )
    # 从 base_person_id 第一段解析“城市名+年份”作为 survey_year（字符串）
    df_clean = df_clean.with_columns(
        pl.col('base_person_id').map_elements(
            extract_survey_label, return_dtype=pl.Utf8
        ).alias('survey_year')
    )
    
    # Convert trip_date to date only (remove time component)
    df_clean = df_clean.with_columns(
        pl.col(trip_date_col).dt.date().alias('trip_date_only')
    )
    
    # Check unique travel purposes
    unique_purposes = df_clean[purpose_col].unique().to_list()
    print(f"\n📋 Found {len(unique_purposes)} unique travel purposes:")
    for i, purpose in enumerate(sorted([str(p) for p in unique_purposes if p is not None]), 1):
        print(f"  {i}. {purpose}")
    
    # Check unique travel modes if mode column exists
    if mode_col:
        unique_modes = df_clean[mode_col].unique().to_list()
        print(f"\n🚗 Found {len(unique_modes)} unique travel modes:")
        for i, mode in enumerate(sorted([str(m) for m in unique_modes if m is not None]), 1):
            print(f"  {i}. {mode}")
    
    # Check unique travel modes if mode column exists
    if mode_col:
        unique_modes = df_clean[mode_col].unique().to_list()
        print(f"\n🚗 Found {len(unique_modes)} unique travel modes:")
        for i, mode in enumerate(sorted([str(m) for m in unique_modes if m is not None]), 1):
            print(f"  {i}. {mode}")
    
    # Step 1: Calculate overall daily travel time per person
    print("\n📊 Step 1: Calculating overall daily travel time...")
    daily_overall_agg = [
        pl.col(travel_time_col).sum().alias('daily_travel_time_minutes'),
        pl.col(weight_col).first().alias('person_weight'),
        pl.col(travel_time_col).count().alias('daily_trip_count')
    ]
    # 新增：人-天唯一趟次计数（优先使用 trip_id）
    if trip_id_col:
        daily_overall_agg.append(pl.col(trip_id_col).n_unique().alias('daily_unique_trip_count'))
    else:
        daily_overall_agg.append(pl.len().alias('daily_unique_trip_count'))
    # 第一轮聚合：用原始列名取值 -> 用别名输出
    for var_name, var_col in available_demo_vars.items():
        if var_col:
            daily_overall_agg.append(pl.col(var_col).first().alias(var_name))
    for var_name, var_col in available_additional_vars.items():
        if var_col:
            daily_overall_agg.append(pl.col(var_col).first().alias(var_name))
    # 将新编码列也纳入（如存在）
    for code_col in ['travel_purpose_code', 'tuu_home_code']:
        if code_col in df_clean.columns:
            daily_overall_agg.append(pl.col(code_col).first().alias(code_col))
    if 'survey_year' in df_clean.columns:
        daily_overall_agg.append(pl.col('survey_year').first().alias('survey_year'))
    daily_overall_stats = df_clean.group_by(['base_person_id', 'trip_date_only']).agg(daily_overall_agg)
    overall_final_agg = [
        # 改为用“每日总时长之和”和“有出行的天数”
        pl.col('daily_travel_time_minutes').sum().alias('sum_daily_travel_time_minutes'),
        pl.col('trip_date_only').n_unique().alias('days_with_trips'),
        pl.col('person_weight').first().alias('person_weight'),
        # total_trips 保持为每日唯一趟次的跨天合计
        pl.col('daily_unique_trip_count').sum().alias('total_trips')
    ]
    # 第二轮聚合：用上一轮的“别名列”（var_name）取值
    for var_name, var_col in available_demo_vars.items():
        if var_col:
            overall_final_agg.append(pl.col(var_name).first().alias(var_name))
    for var_name, var_col in available_additional_vars.items():
        if var_col:
            overall_final_agg.append(pl.col(var_name).first().alias(var_name))
    if 'survey_year' in daily_overall_stats.columns:
        overall_final_agg.append(pl.col('survey_year').first().alias('survey_year'))
    overall_person_stats = daily_overall_stats.group_by('base_person_id').agg(overall_final_agg)
    # days+1 重算 + 重算后仍>1440置0
    avg_candidate_overall = (
        pl.col('sum_daily_travel_time_minutes')
        / pl.when((pl.col('sum_daily_travel_time_minutes') / pl.col('days_with_trips')).gt(1440))
             .then(pl.col('days_with_trips') + 1)
             .otherwise(pl.col('days_with_trips'))
    )
    overall_person_stats = overall_person_stats.with_columns(
        pl.when(avg_candidate_overall.gt(1440))
          .then(pl.lit(0))
          .otherwise(avg_candidate_overall)
          .alias('avg_daily_travel_time_minutes_overall')
    )
    print(f"Overall person stats: {len(overall_person_stats)} persons")
    
    # Step 2: Calculate daily travel time by purpose
    print("\n🎯 Step 2: Calculating travel time by purpose...")
    daily_purpose_agg = [
        pl.col(travel_time_col).sum().alias('daily_purpose_travel_time_minutes'),
        pl.col(weight_col).first().alias('person_weight'),
        pl.col(travel_time_col).count().alias('daily_purpose_trip_count')
    ]
    # 新增：每日“目的”唯一趟次计数
    if trip_id_col:
        daily_purpose_agg.append(pl.col(trip_id_col).n_unique().alias('daily_purpose_unique_trip_count'))
    else:
        daily_purpose_agg.append(pl.len().alias('daily_purpose_unique_trip_count'))
    for var_name, var_col in available_demo_vars.items():
        if var_col:
            daily_purpose_agg.append(pl.col(var_col).first().alias(var_name))
    for var_name, var_col in available_additional_vars.items():
        if var_col:
            daily_purpose_agg.append(pl.col(var_col).first().alias(var_name))
    # 将编码列也纳入（如存在），但避免与分组键重复；purpose列使用原始文本，不调用编码
    for code_col in ['tuu_home_code', 'travel_purpose_code']:
        if code_col in df_clean.columns and code_col != purpose_col:
            daily_purpose_agg.append(pl.col(code_col).first().alias(code_col))
    if 'survey_year' in df_clean.columns:
        daily_purpose_agg.append(pl.col('survey_year').first().alias('survey_year'))
    daily_purpose_stats = df_clean.group_by(['base_person_id', 'trip_date_only', purpose_col]).agg(daily_purpose_agg)
    person_purpose_agg = [
        pl.col('daily_purpose_travel_time_minutes').sum().alias('sum_daily_purpose_travel_time_minutes'),
        pl.col('person_weight').first().alias('person_weight'),
        pl.col('daily_purpose_trip_count').sum().alias('total_purpose_trips'),
        pl.col('daily_purpose_trip_count').mean().alias('avg_daily_purpose_trips'),
        pl.col('trip_date_only').n_unique().alias('days_with_purpose_trips')
    ]
    # 第二轮（按目的）聚合：用上一轮的“别名列”（var_name）取值
    for var_name, var_col in available_demo_vars.items():
        if var_col:
            person_purpose_agg.append(pl.col(var_name).first().alias(var_name))
    for var_name, var_col in available_additional_vars.items():
        if var_col:
            person_purpose_agg.append(pl.col(var_name).first().alias(var_name))
    if 'survey_year' in daily_purpose_stats.columns:
        person_purpose_agg.append(pl.col('survey_year').first().alias('survey_year'))
    person_purpose_stats = daily_purpose_stats.group_by(['base_person_id', purpose_col]).agg(person_purpose_agg)
    # days+1 重算 + 重算后仍>1440置0
    avg_candidate_purpose = (
        pl.col('sum_daily_purpose_travel_time_minutes')
        / pl.when((pl.col('sum_daily_purpose_travel_time_minutes') / pl.col('days_with_purpose_trips')).gt(1440))
             .then(pl.col('days_with_purpose_trips') + 1)
             .otherwise(pl.col('days_with_purpose_trips'))
    )
    person_purpose_stats = person_purpose_stats.with_columns(
        pl.when(avg_candidate_purpose.gt(1440)).then(pl.lit(0)).otherwise(avg_candidate_purpose)
          .alias('avg_daily_purpose_travel_time_minutes')
    )
    
    print(f"Person-purpose combinations: {len(person_purpose_stats)}")
    
    # Step 2b: Calculate daily travel time by mode (if available)
    if mode_col:
        print("\n🎯 Step 2b: Calculating travel time by mode...")
        daily_mode_agg = [
            pl.col(travel_time_col).sum().alias('daily_mode_travel_time_minutes'),
            pl.col(weight_col).first().alias('person_weight'),
            pl.col(travel_time_col).count().alias('daily_mode_trip_count')
        ]
        # 新增：每日“方式”唯一趟次计数
        if trip_id_col:
            daily_mode_agg.append(pl.col(trip_id_col).n_unique().alias('daily_mode_unique_trip_count'))
        else:
            daily_mode_agg.append(pl.len().alias('daily_mode_unique_trip_count'))
        for var_name, var_col in available_demo_vars.items():
            if var_col:
                daily_mode_agg.append(pl.col(var_col).first().alias(var_name))
        for var_name, var_col in available_additional_vars.items():
            if var_col:
                daily_mode_agg.append(pl.col(var_col).first().alias(var_name))
        if 'survey_year' in df_clean.columns:
            daily_mode_agg.append(pl.col('survey_year').first().alias('survey_year'))

        daily_mode_stats = df_clean.group_by(['base_person_id', 'trip_date_only', mode_col]).agg(daily_mode_agg)

        person_mode_agg = [
            pl.col('daily_mode_travel_time_minutes').sum().alias('sum_daily_mode_travel_time_minutes'),
            pl.col('person_weight').first().alias('person_weight'),
            pl.col('daily_mode_trip_count').sum().alias('total_mode_trips'),
            pl.col('daily_mode_trip_count').mean().alias('avg_daily_mode_trips'),
            pl.col('trip_date_only').n_unique().alias('days_with_mode_trips')
        ]
        for var_name, var_col in available_demo_vars.items():
            if var_col:
                person_mode_agg.append(pl.col(var_name).first().alias(var_name))
        for var_name, var_col in available_additional_vars.items():
            if var_col:
                person_mode_agg.append(pl.col(var_name).first().alias(var_name))
        if 'survey_year' in daily_mode_stats.columns:
            person_mode_agg.append(pl.col('survey_year').first().alias('survey_year'))

        person_mode_stats = daily_mode_stats.group_by(['base_person_id', mode_col]).agg(person_mode_agg)

        # days+1重算 + 重算后仍>1440置0
        avg_candidate_mode = (
            pl.col('sum_daily_mode_travel_time_minutes')
            / pl.when((pl.col('sum_daily_mode_travel_time_minutes') / pl.col('days_with_mode_trips')).gt(1440))
                 .then(pl.col('days_with_mode_trips') + 1)
                 .otherwise(pl.col('days_with_mode_trips'))
        )
        person_mode_stats = person_mode_stats.with_columns(
            pl.when(avg_candidate_mode.gt(1440))
              .then(pl.lit(0))
              .otherwise(avg_candidate_mode)
              .alias('avg_daily_mode_travel_time_minutes')
        )
        print(f"Person-mode combinations: {len(person_mode_stats)}")
    
    # Step 3: Pivot purpose data to get one row per person with columns for each purpose
    print("\n🔄 Step 3: Creating purpose pivot table...")
    demo_cols = [var_name for var_name in available_demo_vars.keys() if available_demo_vars[var_name]]
    additional_cols = [var_name for var_name in available_additional_vars.keys() if available_additional_vars[var_name]]
    pivot_index = ['base_person_id', 'person_weight'] + demo_cols + additional_cols
    # 将 survey_year 纳入透视索引（如已存在）
    if 'survey_year' in daily_purpose_stats.columns:
        pivot_index.append('survey_year')
    
    # Pivot only the travel time values
    purpose_pivot = person_purpose_stats.pivot(
        index=pivot_index,
        on=purpose_col,
        values='avg_daily_purpose_travel_time_minutes'
    )
    
    # Fill null values with 0 for missing purposes
    purpose_pivot = purpose_pivot.fill_null(0)
    
    # Rename purpose columns to have clear names
    purpose_time_cols = [col for col in purpose_pivot.columns if col not in pivot_index]
    rename_dict = {}
    for col in purpose_time_cols:
        new_name = f"purpose_avg_daily_travel_time_minutes_{col}"
        rename_dict[col] = new_name
    
    if rename_dict:
        purpose_pivot = purpose_pivot.rename(rename_dict)
    
    print(f"Purpose pivot table: {len(purpose_pivot)} persons with {len(purpose_pivot.columns)} columns")
    
    # Step 3b: Creating mode pivot table (if available)
    if mode_col:
        print("\n🔄 Step 3b: Creating mode pivot table...")
        mode_pivot = person_mode_stats.pivot(
            index=pivot_index,
            on=mode_col,
            values='avg_daily_mode_travel_time_minutes'
        ).fill_null(0)

        mode_time_cols = [col for col in mode_pivot.columns if col not in pivot_index]
        mode_rename_dict = {col: f"mode_avg_daily_travel_time_minutes_{col}" for col in mode_time_cols}
        if mode_rename_dict:
            mode_pivot = mode_pivot.rename(mode_rename_dict)
        print(f"Mode pivot table: {len(mode_pivot)} persons with {len(mode_pivot.columns)} columns")
    
    # Step 4: Merge overall and purpose data
    print("\n🔗 Step 4: Merging overall and purpose data...")
    
    # Remove duplicate columns from purpose_pivot before joining
    # Keep only base_person_id and purpose-specific columns
    purpose_only_cols = ['base_person_id'] + [col for col in purpose_pivot.columns if col.startswith('purpose_avg_daily_travel_time_minutes_')]
    purpose_pivot_clean = purpose_pivot.select(purpose_only_cols)
    
    # Merge overall stats with purpose pivot
    comprehensive_data = overall_person_stats.join(
        purpose_pivot_clean,
        on='base_person_id',
        how='left'
    )

    # Merge mode pivot if available
    if mode_col:
        mode_only_cols = ['base_person_id'] + [col for col in mode_pivot.columns if col.startswith('mode_avg_daily_travel_time_minutes_')]
        mode_pivot_clean = mode_pivot.select(mode_only_cols)
        comprehensive_data = comprehensive_data.join(mode_pivot_clean, on='base_person_id', how='left')
    
    # Fill null values with 0 for missing purposes and modes
    comprehensive_data = comprehensive_data.fill_null(0)
    
    print(f"Comprehensive data: {len(comprehensive_data)} persons with {len(comprehensive_data.columns)} columns")
    
    # Reorder columns for better readability
    # Start with person ID and demographics
    ordered_cols = ['base_person_id']
    
    # Add demographic variables
    for var_name in available_demo_vars.keys():
        if available_demo_vars[var_name] and var_name in comprehensive_data.columns:
            ordered_cols.append(var_name)
    
    # Add additional variables (tuu_home and reference_person_link)
    for var_name in available_additional_vars.keys():
        if available_additional_vars[var_name] and var_name in comprehensive_data.columns:
            ordered_cols.append(var_name)
    
    # Add overall travel time metrics（移除avg_daily_trips、days_with_trips）
    overall_cols = ['avg_daily_travel_time_minutes_overall', 'person_weight', 'total_trips']
    for col in overall_cols:
        if col in comprehensive_data.columns:
            ordered_cols.append(col)
    
    # Add purpose-specific columns
    purpose_cols = [col for col in comprehensive_data.columns if col.startswith('purpose_avg_daily_travel_time_minutes_')]
    purpose_cols.sort()
    ordered_cols.extend(purpose_cols)

    # Add mode-specific columns
    mode_cols = [col for col in comprehensive_data.columns if col.startswith('mode_avg_daily_travel_time_minutes_')]
    mode_cols.sort()
    ordered_cols.extend(mode_cols)
    
    # =========================
    # 追加“平均每日距离”总体与按目的输出，并并入综合数据
    # =========================
    if distance_col:
        print("🚶 Calculating average daily travel distance (overall & by purpose)...")

        # 修改：与时间一致，按 base_person_id + trip_date_only 聚合，并附带“每日唯一趟次”用于加权
        daily_distance = df_clean.group_by(['base_person_id', 'trip_date_only']).agg([
            pl.col(distance_col).sum().alias('daily_travel_distance_km'),
            (pl.col(trip_id_col).n_unique() if trip_id_col else pl.len()).alias('daily_unique_trip_count')
        ])

        # 修改：总体“跨天平均距离”按唯一趟次加权
        avg_daily_distance = daily_distance.group_by('base_person_id').agg(
            pl.col('daily_travel_distance_km').mean().alias('avg_daily_travel_dist')
        )

        # 按目的：日+目的聚合，并加“每日唯一趟次”
        purpose_daily_distance = df_clean.group_by(['base_person_id', 'trip_date_only', purpose_col]).agg([
            pl.col(distance_col).sum().alias('purpose_daily_travel_distance_km'),
            (pl.col(trip_id_col).n_unique() if trip_id_col else pl.len()).alias('purpose_daily_unique_trip_count')
        ])

        # 修改：目的维度“跨天平均距离”按唯一趟次加权
        purpose_avg_daily_distance = purpose_daily_distance.group_by(['base_person_id', purpose_col]).agg([
            pl.col('purpose_daily_travel_distance_km').mean().alias('purpose_avg_daily_travel_dist')
        ])

        # 透视为列：purpose_avg_daily_travel_dist_{目的值}
        purpose_dist_pivot = purpose_avg_daily_distance.pivot(
            index='base_person_id',
            on=purpose_col,
            values='purpose_avg_daily_travel_dist'
        ).rename({
            c: f"purpose_avg_daily_travel_dist_{c}" for c in purpose_avg_daily_distance[purpose_col].unique().to_list()
        })

        # 找到已构造的综合数据变量；若变量名不同则回退重建
        base_df = locals().get('comprehensive_df', locals().get('comprehensive_data', None))
        if base_df is None:
            print("ℹ️ 未找到综合数据变量，使用 overall_person_stats 与 purpose_pivot 重建综合数据以并入距离列。")
            base_df = overall_person_stats.join(purpose_pivot, on='base_person_id', how='left')

        # 按方式（若存在）：日+方式聚合，并加“每日唯一趟次”
        if mode_col:
            print("🚗 Calculating average daily travel distance by mode...")
            mode_daily_distance = df_clean.group_by(['base_person_id', 'trip_date_only', mode_col]).agg([
                pl.col(distance_col).sum().alias('mode_daily_travel_distance_km'),
                (pl.col(trip_id_col).n_unique() if trip_id_col else pl.len()).alias('mode_daily_unique_trip_count')
            ])
            # 修改：方式维度“跨天平均距离”按唯一趟次加权
            mode_avg_daily_distance = mode_daily_distance.group_by(['base_person_id', mode_col]).agg([
                pl.col('mode_daily_travel_distance_km').mean().alias('mode_avg_daily_travel_dist')
            ])
            mode_dist_pivot = mode_avg_daily_distance.pivot(
                index='base_person_id',
                on=mode_col,
                values='mode_avg_daily_travel_dist'
            )
            mode_rename_map = {
                c: f"mode_avg_daily_travel_dist_{c}"
                for c in mode_dist_pivot.columns
                if c != 'base_person_id'
            }
            mode_dist_pivot = mode_dist_pivot.rename(mode_rename_map)
            
            # 并入出行方式距离列
            base_df = base_df.join(mode_dist_pivot, on='base_person_id', how='left')
            print(f"✅ Added mode distance columns: {list(mode_rename_map.values())}")

        # 并入总体与目的的距离列
        base_df = base_df.join(avg_daily_distance, on='base_person_id', how='left')
        base_df = base_df.join(purpose_dist_pivot, on='base_person_id', how='left')

        # 将并入距离列后的结果写回最终综合数据（关键修复）
        comprehensive_data = base_df
        print(f"✅ Added distance columns. Columns now: {comprehensive_data.shape[1]}")
    else:
        print("⚠️ 距离列未找到（如 trip_travel_distance_km 或 trip_euclidean_distance_km），跳过距离统计。")

    # Add any remaining columns
    remaining_cols = [col for col in comprehensive_data.columns if col not in ordered_cols]
    ordered_cols.extend(remaining_cols)
    comprehensive_data = comprehensive_data.select(ordered_cols)
    
    return comprehensive_data

def generate_summary_statistics(df: pl.DataFrame) -> Dict:
    """
    Generate summary statistics for the comprehensive travel time analysis
    """
    print("📊 Generating summary statistics...")
    
    # Calculate weighted statistics for overall travel time
    total_weight = df['person_weight'].sum()
    weighted_sum = (df['avg_daily_travel_time_minutes_overall'] * df['person_weight']).sum()
    weighted_avg_time = weighted_sum / total_weight / 60.0  # Convert to hours
    
    # Basic statistics
    stats = {
        'total_persons': len(df),
        'total_weight': total_weight,
        'avg_travel_time_hours': weighted_avg_time,
        'min_travel_time_hours': (df['avg_daily_travel_time_minutes_overall'].min() / 60.0),
        'max_travel_time_hours': (df['avg_daily_travel_time_minutes_overall'].max() / 60.0),
        'total_trips': df['total_trips'].sum(),
        'avg_trips_per_person': df['total_trips'].mean()
    }
    
    # Add purpose-specific statistics
    purpose_stats = {}
    purpose_time_cols = [col for col in df.columns if col.startswith('purpose_avg_daily_travel_time_minutes_')]
    
    for col in purpose_time_cols:
        purpose_name = col.replace('purpose_avg_daily_travel_time_minutes_', '')
        # Calculate weighted average for this purpose
        purpose_weighted_sum = (df[col] * df['person_weight']).sum()
        purpose_weighted_avg = purpose_weighted_sum / total_weight / 60.0  # Convert to hours
        purpose_stats[f'{purpose_name}_avg_hours'] = purpose_weighted_avg
    
    stats['purpose_stats'] = purpose_stats
    
    # Add statistics for additional variables if available
    if 'tuu_home' in df.columns:
        tuu_home_stats = df['tuu_home'].value_counts().to_dict()
        stats['tuu_home_distribution'] = tuu_home_stats
    
    if 'reference_person_link' in df.columns:
        ref_person_stats = df['reference_person_link'].value_counts().to_dict()
        stats['reference_person_link_distribution'] = ref_person_stats
    
    return stats

def main():
    """
    Main function to generate comprehensive CSV with one row per person
    """
    print("🚗 Generating Comprehensive Travel Time CSV per Person with TUU Home and Reference Person Link")
    print("   每人一行包含所有目的时间列、总体每日出行时间、社会人口统计学变量、tuu_home和reference_person_link")
    print("   Output: Single CSV file with one row per person")
    print("=" * 80)
    
    # Input and output paths - UPDATED INPUT PATH
    input_file = "/Users/fengzhonghui/Desktop/MOBIS/1002/1029/all.household.trips.with_persons.with_tuu_home.parquet"
    output_dir = "/Users/fengzhonghui/Desktop/MOBIS/1002/1029"
    
    # Create output directory
    os.makedirs(output_dir, exist_ok=True)
    
    # Check if input file exists
    if not Path(input_file).exists():
        print(f"❌ Input file not found: {input_file}")
        return
    
    try:
        # Check available memory
        available_memory = psutil.virtual_memory().available / (1024**3)  # GB
        print(f"\n💾 Available memory: {available_memory:.2f} GB")
        
        # Step 1: Read sample data and check structure using Polars directly
        print("\n📊 Step 1: Reading sample data and checking structure...")
        print(f"📊 Checking data structure: {Path(input_file).name}")
        
        # 直接使用Polars读取样本数据，保持字典编码
        print("🔄 使用Polars直接读取样本...")
        df_sample = pl.read_parquet(input_file).head(1000)
        print("✅ Polars读取成功")
        
        print(f"Total columns: {len(df_sample.columns)}")
        print(f"Sample size: {len(df_sample)} rows")
        
        # 检查数据结构
        structure_info = check_data_structure(df_sample)
        
        if not structure_info['success']:
            print("❌ Failed to check data structure")
            return
        
        # Step 2: Read the full dataset using Polars directly
        print("\n📂 Step 2: Reading full dataset...")
        print("🔄 使用Polars直接读取完整数据...")
        
        # 直接使用Polars读取完整数据，保持字典编码
        df = pl.read_parquet(input_file)
        print("✅ 完整数据读取成功")
        
        print(f"Loaded {len(df)} records with {len(df.columns)} columns")
        
        # 应用woman与reference_person_link编码（含既有编码规则）
        df = apply_encoding_rules(df)
        print("✅ 已应用编码：person_woman、person_reference_person_link（以及脚本中定义的其他编码）")
        
        # Step 3: Calculate comprehensive travel time data
        print("\n⏱️ Step 3: Calculating comprehensive travel time data...")
        comprehensive_results = calculate_comprehensive_travel_time_per_person(df, structure_info['key_columns'])
        
        # Step 4: Save results with memory-aware approach
        if comprehensive_results is not None:
            print("\n💾 Step 4: Saving results...")
            
            # Generate output filename with timestamp
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_file = os.path.join(output_dir, f"comprehensive_travel_time_per_person_with_tuu_{timestamp}.csv")
            output_file_parquet = os.path.join(output_dir, f"comprehensive_travel_time_per_person_with_tuu_{timestamp}.parquet")
            
            # Always save Parquet first (more efficient and reliable)
            try:
                comprehensive_results.write_parquet(output_file_parquet)
                print(f"✅ Parquet file saved: {output_file_parquet}")
            except Exception as e:
                print(f"❌ Failed to save Parquet: {e}")
                return
            
            # Save CSV with memory-aware batch processing
            total_rows = len(comprehensive_results)
            print(f"📊 Processing {total_rows:,} rows for CSV export...")
            
            if available_memory < 4 or total_rows > 200000:  # Use batch processing for large datasets or low memory
                print("⚠️ Using batch processing for CSV export...")
                batch_size = 50000  # 每批5万条记录
                
                try:
                    for i in range(0, total_rows, batch_size):
                        batch_end = min(i + batch_size, total_rows)
                        batch_data = comprehensive_results.slice(i, batch_end - i)
                        
                        if i == 0:
                            # 第一批包含表头
                            batch_data.write_csv(output_file)
                            print(f"📝 Batch 1/{(total_rows-1)//batch_size + 1} saved (rows {i+1}-{batch_end})")
                        else:
                            # 后续批次追加，不包含表头
                            with open(output_file, 'a') as f:
                                batch_data.write_csv(f, include_header=False)
                            print(f"📝 Batch {i//batch_size + 1}/{(total_rows-1)//batch_size + 1} saved (rows {i+1}-{batch_end})")
                    
                    print(f"✅ CSV file saved: {output_file}")
                except Exception as e:
                    print(f"❌ CSV batch processing failed: {e}")
                    print("✅ Parquet file is still available for use")
            else:
                # Direct save for smaller datasets
                try:
                    comprehensive_results.write_csv(output_file)
                    print(f"✅ CSV file saved: {output_file}")
                except Exception as e:
                    print(f"❌ Direct CSV save failed: {e}")
                    print("✅ Parquet file is still available for use")
            
            print(f"📊 Total persons in output: {len(comprehensive_results):,}")
            print(f"📊 Total columns in output: {len(comprehensive_results.columns)}")
            
            # Generate and save statistics summary
            print("\n📈 Step 5: Generating statistics summary...")
            stats_file = None
            try:
                stats = generate_summary_statistics(comprehensive_results)
                
                # Save statistics to text file
                stats_file = os.path.join(output_dir, f"travel_time_statistics_with_tuu_{timestamp}.txt")
                with open(stats_file, 'w', encoding='utf-8') as f:
                    f.write("=" * 80 + "\n")
                    f.write("COMPREHENSIVE TRAVEL TIME STATISTICS WITH TUU HOME\n")
                    f.write("=" * 80 + "\n\n")
                    
                    f.write(f"Total Persons: {stats['total_persons']:,}\n")
                    f.write(f"Total Weight: {stats['total_weight']:,.2f}\n")
                    f.write(f"Average Travel Time: {stats['avg_travel_time_hours']:.2f} hours/day\n")
                    f.write(f"Min Travel Time: {stats['min_travel_time_hours']:.2f} hours/day\n")
                    f.write(f"Max Travel Time: {stats['max_travel_time_hours']:.2f} hours/day\n")
                    f.write(f"Total Trips: {stats['total_trips']:,}\n")
                    f.write(f"Average Trips per Person: {stats['avg_trips_per_person']:.2f}\n\n")
                    
                    f.write("PURPOSE-SPECIFIC STATISTICS:\n")
                    f.write("-" * 40 + "\n")
                    for purpose, hours in stats['purpose_stats'].items():
                        f.write(f"{purpose}: {hours:.2f} hours/day\n")
                    
                    # Add TUU Home distribution if available
                    if 'tuu_home_distribution' in stats:
                        f.write("\nTUU HOME DISTRIBUTION:\n")
                        f.write("-" * 40 + "\n")
                        for tuu_value, count in stats['tuu_home_distribution'].items():
                            f.write(f"{tuu_value}: {count} persons\n")
                    
                    # Add Reference Person Link distribution if available
                    if 'reference_person_link_distribution' in stats:
                        f.write("\nREFERENCE PERSON LINK DISTRIBUTION:\n")
                        f.write("-" * 40 + "\n")
                        for ref_value, count in stats['reference_person_link_distribution'].items():
                            f.write(f"{ref_value}: {count} persons\n")
                
                print(f"✅ Statistics summary saved to: {stats_file}")
            except Exception as e:
                print(f"❌ Failed to generate statistics: {e}")
            
            print("\n🎉 Analysis completed successfully!")
            print(f"📁 Output directory: {output_dir}")
            print(f"📄 Parquet file: {os.path.basename(output_file_parquet)}")
            if os.path.exists(output_file):
                print(f"📄 CSV file: {os.path.basename(output_file)}")
            if stats_file and os.path.exists(stats_file):
                print(f"📊 Statistics file: {os.path.basename(stats_file)}")
        else:
            print("❌ Failed to calculate comprehensive travel time data")
            
    except Exception as e:
        print(f"❌ Error during analysis: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()