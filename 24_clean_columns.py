import argparse
import pandas as pd
import sys

def main():
    parser = argparse.ArgumentParser(description="删除指定列并重命名列（默认覆盖原CSV）")
    parser.add_argument(
        "--input_csv",
        default="/Users/fengzhonghui/Desktop/MOBIS/1002/1029/comprehensive_per_person_all_Dec_29_final.csv",
        help="输入 CSV 文件路径（默认使用指定路径）"
    )
    parser.add_argument(
        "--output_csv",
        default=None,
        help="输出 CSV 文件路径（默认与输入相同，直接覆盖）"
    )
    args = parser.parse_args()

    input_csv = args.input_csv
    output_csv = args.output_csv or input_csv

    try:
        df = pd.read_stata(input_csv)
    except Exception as e:
        print(f"[错误] 无法读取 DTA: {input_csv}\n{e}")
        sys.exit(1)

    # 删除列（新增 days_with_trips）
    drop_cols = ["mode_avg_daily_travel_time_minutes_null", "mode_avg_daily_travel_dist_null", "days_with_trips", "sum_daily_travel_time_minutes"]
    existing_to_drop = [c for c in drop_cols if c in df.columns]
    if existing_to_drop:
        df.drop(columns=existing_to_drop, inplace=True)
        print(f"[信息] 已删除列: {existing_to_drop}")
    else:
        print("[信息] 未找到需删除的列，跳过删除")




    # 保存
    try:
        df.to_csv(output_csv, index=False)
        print(f"[完成] 已保存至：{output_csv}")
    except Exception as e:
        print(f"[错误] 无法写入输出文件: {output_csv}\n{e}")
        sys.exit(1)

if __name__ == "__main__":
    main()