import argparse
import sys
import os
import pandas as pd


def load_sheets_by_index_range(excel_path: str, start_index: int, end_index: int) -> list[tuple[str, pd.DataFrame]]:
    """
    读取 Excel 所有工作表后，选取索引范围内的工作表（闭区间），返回 (sheet_name, df) 列表。
    - 索引按 Excel 中工作表顺序，0 为第一个工作表（即 Sheet1）
    """
    try:
        all_sheets = pd.read_excel(excel_path, sheet_name=None, dtype=object)
    except Exception as e:
        print(f"[错误] 无法读取 Excel: {excel_path}\n{e}")
        sys.exit(1)

    sheet_names = list(all_sheets.keys())
    if not sheet_names:
        print("[错误] Excel 文件没有任何工作表")
        sys.exit(1)

    selected = []
    for idx in range(start_index, end_index + 1):
        if idx < 0 or idx >= len(sheet_names):
            print(f"[警告] 跳过无效工作表索引: {idx}（总表数: {len(sheet_names)}）")
            continue
        name = sheet_names[idx]
        df_map = all_sheets[name]
        selected.append((name, df_map))

    if not selected:
        print(f"[错误] 在索引范围 [{start_index}, {end_index}] 内没有可用的工作表")
        sys.exit(1)

    print(f"[信息] 已选取工作表 {len(selected)} 个：{[n for n, _ in selected]}")
    return selected


def build_mapping_from_df(df_map: pd.DataFrame) -> dict:
    """
    使用映射表的前两列作为 A 列（旧值）-> B 列（新值）的映射。
    - 跳过空值，去除前后空格（若为字符串）
    """
    if df_map.shape[1] < 2:
        print(f"[错误] 映射表列数不足（至少需要两列），实际: {df_map.shape[1]}")
        return {}

    old_series = df_map.iloc[:, 0]
    new_series = df_map.iloc[:, 1]

    # 统一处理缺失与去空白
    def _clean(s):
        s = s.copy()
        if s.dtype == "object":
            s = s.astype(str).str.strip()
            s = s.replace({"": pd.NA})
        return s

    old_clean = _clean(old_series)
    new_clean = _clean(new_series)

    valid = (~old_clean.isna()) & (~new_clean.isna())
    mapping = dict(zip(old_clean[valid].tolist(), new_clean[valid].tolist()))
    return mapping


def map_column_values(df: pd.DataFrame, col: str, mapping: dict) -> None:
    """
    对 df[col] 进行值替换：
    - 优先直接类型匹配映射
    - 若未命中且映射键均为字符串，则尝试将原值转为字符串后再次映射
    - 最终对未命中项保留原值
    """
    if not mapping:
        print(f"[提示] 变量 {col} 的映射为空，跳过")
        return

    original = df[col]
    mapped = original.map(mapping)

    # 回退：若键为字符串，尝试将原值转字符串后映射
    if mapped.isna().any() and all(isinstance(k, str) for k in mapping.keys()):
        mapped_str = original.astype(str).map(mapping)
        mapped = mapped.where(~mapped.isna(), mapped_str)

    # 保留未命中为原值
    changed_mask = ~mapped.isna() & (mapped != original)
    df[col] = mapped.where(~mapped.isna(), original)

    total = len(df)
    changed = int(changed_mask.sum())
    print(f"[信息] 变量 {col} 映射完成：修改 {changed}/{total} 条；未命中 {int(mapped.isna().sum())} 条（保留原值）")


def main():
    parser = argparse.ArgumentParser(description="按 Excel 多工作表对 CSV 中对应变量取值进行映射替换（工作表名必须与变量名一致）")
    parser.add_argument(
        "--input_csv",
        default="/Users/fengzhonghui/Desktop/MOBIS/1002/1029/comprehensive_per_person_all_Dec_29_all_ages_renamed.csv",
        help="输入 CSV 路径"
    )
    parser.add_argument(
        "--excel_path",
        default="/Users/fengzhonghui/Desktop/MOBIS/1002/1030/RENAME.xlsx",
        help="包含映射的 Excel 路径"
    )
    parser.add_argument(
        "--start_sheet_index",
        type=int,
        default=1,  # 第2个工作表（Sheet2）
        help="起始工作表索引（0 为第1个，默认 1 即第2个）"
    )
    parser.add_argument(
        "--end_sheet_index",
        type=int,
        default=6,  # 第7个工作表（Sheet7）
        help="结束工作表索引（默认 6 即第7个）"
    )
    parser.add_argument(
        "--output_csv",
        default="/Users/fengzhonghui/Desktop/MOBIS/1002/1029/comprehensive_per_person_all_Dec_29_all_ages_mapped.csv",
        help="输出 CSV 路径"
    )

    args = parser.parse_args()

    print("[开始] 读取输入 CSV 与 Excel 映射")
    print(f"  - 输入 CSV: {args.input_csv}")
    print(f"  - Excel: {args.excel_path} (sheet_index范围: {args.start_sheet_index}..{args.end_sheet_index})")
    print(f"  - 输出 CSV: {args.output_csv}")

    # 读取 CSV
    try:
        df = pd.read_csv(args.input_csv, low_memory=False)
    except Exception as e:
        print(f"[错误] 无法读取 CSV: {args.input_csv}\n{e}")
        sys.exit(1)

    # 重命名 base_person_id -> IdIndiv（若存在）
    if "base_person_id" in df.columns:
        df.rename(columns={"base_person_id": "IdIndiv"}, inplace=True)
        print("[信息] 已重命名列：base_person_id -> IdIndiv")
    else:
        print("[信息] 未找到列 base_person_id，跳过重命名")

    # 读取并应用每个工作表的值映射（工作表名必须为 df 中的变量名）
    sheets = load_sheets_by_index_range(args.excel_path, args.start_sheet_index, args.end_sheet_index)
    for sheet_name, df_map in sheets:
        target_var = sheet_name  # 工作表名即目标变量名
        if target_var not in df.columns:
            print(f"[警告] 变量 {target_var} 不在 CSV 列中，跳过该工作表")
            continue

        mapping = build_mapping_from_df(df_map)
        # 预览映射前若干条
        if mapping:
            preview_items = list(mapping.items())[:5]
            print(f"[预览] 变量 {target_var} 映射示例（最多5条）：{preview_items}")
        map_column_values(df, target_var, mapping)

    # 保存
    try:
        df.to_csv(args.output_csv, index=False)
        print(f"[完成] 已保存结果至：{args.output_csv}")
    except Exception as e:
        print(f"[错误] 无法写入输出文件: {args.output_csv}\n{e}")
        sys.exit(1)


if __name__ == "__main__":
    main()