import argparse
from pathlib import Path
import pandas as pd


def build_region_hh_id(df: pd.DataFrame) -> pd.DataFrame:
    # 确保必要列存在
    required = ["survey_year", "household_id"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise KeyError(f"缺少必要列: {', '.join(missing)}")

    # 转字符串并清理
    survey_year = df["survey_year"].astype(str).str.strip()
    household_id = df["household_id"].astype(str).str.strip()

    # 去除常见的“空值字符串”，并用 Unknown 填充
    clean_map = {"nan": "", "NaN": "", "None": "", "": ""}
    survey_year_clean = survey_year.replace(clean_map)
    household_id_clean = household_id.replace(clean_map)

    survey_year_final = survey_year_clean.where(survey_year_clean.ne(""), "Unknown")
    household_id_final = household_id_clean.where(household_id_clean.ne(""), "Unknown")

    # 组合为 region_hh_id
    df["region_hh_id"] = survey_year_final + "_" + household_id_final
    return df


def main():
    parser = argparse.ArgumentParser(description="为CSV新增 region_hh_id 列（survey_year_household_id）")
    parser.add_argument(
        "--input",
        type=str,
        default="/Users/fengzhonghui/Desktop/MOBIS/1002/1029/comprehensive_travel_time_per_person_with_tuu_20251229_152321.csv",
        help="输入CSV路径"
    )
    args = parser.parse_args()

    in_path = Path(args.input)
    if not in_path.exists():
        raise FileNotFoundError(f"未找到输入文件: {in_path}")

    print(f"读取: {in_path}")
    df = pd.read_csv(in_path, low_memory=False)

    df = build_region_hh_id(df)

    # 输出到同名目录下，文件名加后缀
    out_path = in_path.with_name(f"{in_path.stem}_with_region_hh_id.csv")
    print(f"写出: {out_path}")
    df.to_csv(out_path, index=False)
    print("✅ 完成：已新增列 region_hh_id 并写出至同目录。")


if __name__ == "__main__":
    main()