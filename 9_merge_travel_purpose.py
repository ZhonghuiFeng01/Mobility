#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Merge origin_purpose_group and destination_purpose_group into travel_purpose
合并origin_purpose_group和destination_purpose_group为travel_purpose

Rules:
- When both are the same: take the value (home -> other)
- When different: priority order: work > education > task > leisure > escort > shopping > other
"""

import polars as pl
import pandas as pd
from pathlib import Path
import os
from datetime import datetime

def merge_travel_purposes(df: pl.DataFrame) -> pl.DataFrame:
    """
    Merge origin_purpose_group and destination_purpose_group into travel_purpose
    """
    print("🔄 Merging travel purpose group columns...")
    
    # Check if required columns exist
    required_cols = ['origin_purpose_group', 'destination_purpose_group']
    missing_cols = [col for col in required_cols if col not in df.columns]
    
    if missing_cols:
        raise ValueError(f"Missing required columns: {missing_cols}")
    
    print(f"Original records: {len(df)}")
    
    # Define priority order (higher index = higher priority)
    priority_order = {
        'other': 0,
        'shopping': 1,
        'escort': 2,  # Updated to include escort
        'leisure': 3,
        'task': 4,
        'education': 5,
        'work': 6
    }
    
    # Function to merge two purposes
    def merge_purposes(orig, dest):
        # Handle null values
        if pd.isna(orig) and pd.isna(dest):
            return 'other'
        elif pd.isna(orig):
            return 'other' if dest == 'home' else dest
        elif pd.isna(dest):
            return 'other' if orig == 'home' else orig
        
        # Convert home to other
        orig_clean = 'other' if orig == 'home' else orig
        dest_clean = 'other' if dest == 'home' else dest
        
        # If same, return the value
        if orig_clean == dest_clean:
            return orig_clean
        
        # If different, choose by priority
        orig_priority = priority_order.get(orig_clean, -1)
        dest_priority = priority_order.get(dest_clean, -1)
        
        # Return the one with higher priority
        if orig_priority > dest_priority:
            return orig_clean
        elif dest_priority > orig_priority:
            return dest_clean
        else:
            # If both have same priority or unknown, default to orig
            return orig_clean
    
    # Apply the merging logic
    df_with_merged = df.with_columns(
        pl.struct(['origin_purpose_group', 'destination_purpose_group'])
        .map_elements(
            lambda x: merge_purposes(x['origin_purpose_group'], x['destination_purpose_group']),
            return_dtype=pl.Utf8
        )
        .alias('travel_purpose')
    )
    
    print(f"✅ Travel purpose column created")
    
    # Show distribution of merged travel purposes
    purpose_counts = df_with_merged['travel_purpose'].value_counts().sort('travel_purpose')
    print("\n📊 Travel purpose distribution:")
    for row in purpose_counts.iter_rows(named=True):
        print(f"  {row['travel_purpose']:12}: {row['count']:8,} ({row['count']/len(df_with_merged)*100:.1f}%)")
    
    return df_with_merged

def main():
    """
    Main function to merge travel purposes and overwrite the dataset
    """
    print("🚗 Merging Travel Purpose Group Columns")
    print("=" * 50)
    
    # File path
    file_path = "/Users/fengzhonghui/Desktop/MOBIS/1002/all.household.trips.with_persons.with_tuu_home.parquet"
    
    # Check if file exists
    if not Path(file_path).exists():
        print(f"❌ File not found: {file_path}")
        return
    
    try:
        # Step 1: Read the dataset
        print("\n📂 Step 1: Reading dataset...")
        df = pl.read_parquet(file_path)
        print(f"Loaded {len(df)} records with {len(df.columns)} columns")
        
        # Show original columns
        if 'origin_purpose_group' in df.columns:
            orig_counts = df['origin_purpose_group'].value_counts().sort('origin_purpose_group')
            print("\n📊 Origin purpose group distribution:")
            for row in orig_counts.iter_rows(named=True):
                purpose_name = str(row['origin_purpose_group']) if row['origin_purpose_group'] is not None else 'None'
                print(f"  {purpose_name:12}: {row['count']:8,}")
        
        if 'destination_purpose_group' in df.columns:
            dest_counts = df['destination_purpose_group'].value_counts().sort('destination_purpose_group')
            print("\n📊 Destination purpose group distribution:")
            for row in dest_counts.iter_rows(named=True):
                purpose_name = str(row['destination_purpose_group']) if row['destination_purpose_group'] is not None else 'None'
                print(f"  {purpose_name:12}: {row['count']:8,}")
        
        # Step 2: Merge travel purposes
        print("\n🔄 Step 2: Merging travel purpose groups...")
        df_merged = merge_travel_purposes(df)
        
        # Step 3: Create backup
        print("\n💾 Step 3: Creating backup...")
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = f"{file_path}.backup_{timestamp}"
        df.write_parquet(backup_path)
        print(f"✅ Backup created: {backup_path}")
        
        # Step 4: Overwrite original file
        print("\n💾 Step 4: Overwriting original dataset...")
        df_merged.write_parquet(file_path)
        print(f"✅ Dataset overwritten: {file_path}")
        
        # Step 5: Verify the result
        print("\n🔍 Step 5: Verifying result...")
        df_verify = pl.read_parquet(file_path)
        print(f"Verified: {len(df_verify)} records with {len(df_verify.columns)} columns")
        
        if 'travel_purpose' in df_verify.columns:
            verify_counts = df_verify['travel_purpose'].value_counts().sort('travel_purpose')
            print("\n📊 Final travel purpose distribution:")
            for row in verify_counts.iter_rows(named=True):
                print(f"  {row['travel_purpose']:12}: {row['count']:8,} ({row['count']/len(df_verify)*100:.1f}%)")
        
        print("\n✅ Process completed successfully!")
        print(f"📝 Note: Original file backed up as {Path(backup_path).name}")
        
    except Exception as e:
        print(f"❌ Error during processing: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()