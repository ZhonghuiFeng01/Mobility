import argparse
import os
import sys
import pandas as pd


def build_mapping_from_excel(excel_path: str, sheet_index: int = 0) -> dict:
    """
    从 Excel 的指定工作表读取映射关系：
    - 使用前两列作为 (旧列名 -> 新列名)
    - 跳过空值、去除前后空格
    - 输出映射规模与重复项提醒
    """
    try:
        # 读取指定工作表；dtype=str 避免数值被转换；engine 自动选择
        df_map = pd.read_excel(excel_path, sheet_name=sheet_index, dtype=str)
    except Exception as e:
        print(f"[错误] 无法读取 Excel: {excel_path} | 工作表索引: {sheet_index}\n{e}")
        sys.exit(1)

    if df_map.shape[1] < 2:
        print(f"[错误] 映射表至少需要两列，实际列数: {df_map.shape[1]}")
        sys.exit(1)

    old_names = df_map.iloc[:, 0].astype(str).str.strip()
    new_names = df_map.iloc[:, 1].astype(str).str.strip()

    # 过滤空/缺失
    valid_mask = (old_names.notna() & new_names.notna() &
                  (old_names != "") & (new_names != ""))
    old_names = old_names[valid_mask]
    new_names = new_names[valid_mask]

    # 检查重复旧名
    dup_old = old_names[old_names.duplicated(keep=False)]
    if not dup_old.empty:
        print("[提示] 映射表中存在重复的旧变量名，后续映射将以最后出现的为准：")
        print(dup_old.unique())

    # 构建映射（后出现的值覆盖前面的）
    mapping = {}
    for o, n in zip(old_names.tolist(), new_names.tolist()):
        mapping[o] = n

    print(f"[信息] 映射关系加载完成。总条目数: {len(mapping)}")
    # 展示前若干条
    preview_items = list(mapping.items())[:10]
    if preview_items:
        print("[预览] 映射示例（最多10条）：")
        for o, n in preview_items:
            print(f"  {o}  ->  {n}")

    return mapping


def rename_columns_in_csv(input_csv: str, mapping: dict, output_csv: str) -> None:
    """
    使用映射关系重命名 CSV 列名：
    - 仅重命名存在于 CSV 的旧列名
    - 输出统计与未命中列表
    """
    try:
        df = pd.read_csv(input_csv, low_memory=False)
    except Exception as e:
        print(f"[错误] 无法读取 CSV: {input_csv}\n{e}")
        sys.exit(1)

    # 在重命名前删除 household_id 列（若存在）
    if 'household_id' in df.columns:
        df.drop(columns=['household_id'], inplace=True)
        print("[信息] 已在重命名前删除列：household_id")
    else:
        print("[信息] 未找到列 household_id，跳过删除")

    original_cols = list(df.columns)
    # 找到可重命名的目标
    to_rename = {old: new for old, new in mapping.items() if old in original_cols}

    missing_in_csv = sorted(set(mapping.keys()) - set(to_rename.keys()))
    if missing_in_csv:
        print(f"[提示] 下列旧变量名未在 CSV 中找到（不会影响执行）：共 {len(missing_in_csv)} 项")
        print(missing_in_csv[:30])
        if len(missing_in_csv) > 30:
            print(f"... 其余 {len(missing_in_csv) - 30} 项省略")

    print(f"[信息] 将重命名的列数: {len(to_rename)}")
    # 执行重命名
    df.rename(columns=to_rename, inplace=True)

    # 保存结果
    try:
        df.to_csv(output_csv, index=False)
        print(f"[完成] 已保存重命名后的 CSV 至：{output_csv}")
    except Exception as e:
        print(f"[错误] 无法写入输出文件: {output_csv}\n{e}")
        sys.exit(1)


def default_output_path(input_csv: str) -> str:
    root, ext = os.path.splitext(input_csv)
    return f"{root}_Nov_2{ext}"


def main():
    parser = argparse.ArgumentParser(description="根据 Excel 映射重命名 CSV 列名（Sheet1: A=旧名, B=新名）")
    parser.add_argument(
        "--input_csv",
        default="/Users/fengzhonghui/Desktop/MOBIS/1002/1029/comprehensive_per_person_all_Dec_29_all_ages.csv",
        help="待重命名的 CSV 文件路径"
    )
    parser.add_argument(
        "--excel_path",
        default="/Users/fengzhonghui/Desktop/MOBIS/1002/1030/RENAME.xlsx",
        help="包含映射关系的 Excel 文件路径（Sheet1）"
    )
    parser.add_argument(
        "--sheet_index",
        type=int,
        default=0,
        help="工作表索引（默认 0，即 Sheet1）"
    )
    parser.add_argument(
        "--output_csv",
        default="/Users/fengzhonghui/Desktop/MOBIS/1002/1029/comprehensive_per_person_all_Dec_29_all_ages_renamed.csv",
        help="输出 CSV 文件路径（默认与输入相同，直接覆盖）"
    )

    args = parser.parse_args()

    if args.output_csv is None:
        args.output_csv = args.input_csv

    print("[开始] 读取映射并重命名列")
    print(f"  - 输入 CSV: {args.input_csv}")
    print(f"  - Excel: {args.excel_path} (sheet_index={args.sheet_index})")
    print(f"  - 输出 CSV: {args.output_csv}")

    mapping = build_mapping_from_excel(args.excel_path, sheet_index=args.sheet_index)
    rename_columns_in_csv(args.input_csv, mapping, args.output_csv)


if __name__ == "__main__":
    main()