import argparse
import os
import sys

def default_output_path(input_parquet: str) -> str:
    root, _ = os.path.splitext(input_parquet)
    return f"{root}.csv"

def _normalize_arrow_table(table):
    """
    规范化 Arrow Table：
    - 平铺 struct 列为多个普通列（列名形如 parent.child）
    - 将字典编码列统一转换为字符串
    - 对剩余的嵌套类型（list/map）做字符串化兜底
    """
    import pyarrow as pa
    import pyarrow.compute as pc

    # 先尝试平铺 struct 列
    try:
        table = table.flatten()
    except Exception:
        pass

    cols, names = [], []
    for i, field in enumerate(table.schema):
        col = table.column(i)
        typ = col.type

        # 字典编码 -> 字符串
        if pa.types.is_dictionary(typ):
            try:
                col = pc.cast(col, pa.string())
            except Exception:
                # 兜底：转 pylist 再转字符串
                arr = col.to_pylist()
                arr = [str(x) if x is not None else None for x in arr]
                col = pa.array(arr, type=pa.string())

        # 对剩余非原始类型进行字符串化（list/map/仍有struct等）
        if pa.types.is_struct(typ) or pa.types.is_list(typ) or pa.types.is_large_list(typ) or pa.types.is_map(typ):
            try:
                col = pc.cast(col, pa.string())
            except Exception:
                arr = col.to_pylist()
                arr = [str(x) if x is not None else None for x in arr]
                col = pa.array(arr, type=pa.string())

        cols.append(col)
        names.append(field.name)

    return pa.Table.from_arrays(cols, names)

def convert_with_pyarrow_direct_csv(input_parquet: str, output_csv: str) -> bool:
    try:
        import pyarrow.parquet as pq
        import pyarrow as pa
        import pyarrow.csv as pacsv
    except Exception as e:
        print(f"[信息] 未安装/无法导入 pyarrow，跳过该方式。{e}")
        return False

    try:
        pf = pq.ParquetFile(input_parquet)
        print(f"[信息] 使用 pyarrow 直接写 CSV。行组数: {pf.num_row_groups}")
        sink = pa.output_stream(output_csv)
        first = True

        for i in range(pf.num_row_groups):
            table = pf.read_row_group(i)
            # 规范化：平铺 struct、字典编码转字符串、嵌套类型字符串化
            table = _normalize_arrow_table(table)

            # 写出（首行写表头）
            pacsv.write_csv(table, sink, write_options=pacsv.WriteOptions(include_header=first))
            print(f"[进度] 已写出 row group {i+1}/{pf.num_row_groups}，行数约: {table.num_rows}")
            first = False

        sink.close()
        print(f"[完成] 已保存 CSV 至：{output_csv}")
        return True
    except Exception as e:
        print(f"[错误] pyarrow 直接写 CSV 失败：\n{e}")
        return False

def convert_with_pandas(input_parquet: str, output_csv: str) -> None:
    import pandas as pd
    try:
        df = pd.read_parquet(input_parquet, engine="fastparquet")
        print(f"[信息] pandas+fastparquet 已读取 Parquet。形状: {df.shape}")
    except Exception as e:
        print(f"[错误] pandas 无法读取 Parquet（建议安装 fastparquet）：\n{e}")
        print("[提示] 使用以下命令安装 fastparquet 后重试：")
        print("  /Users/fengzhonghui/Desktop/MOBIS/.venv/bin/pip install fastparquet")
        sys.exit(1)

    try:
        df.to_csv(output_csv, index=False, encoding="utf-8")
        print(f"[完成] 已保存 CSV 至：{output_csv}")
    except Exception as e:
        print(f"[错误] 无法写入 CSV: {output_csv}\n{e}")
        sys.exit(1)

def main():
    parser = argparse.ArgumentParser(description="将 Parquet 转换为 CSV（优先使用 pyarrow 直接写出，失败则 pandas+fastparquet）。")
    parser.add_argument(
        "--input_parquet",
        default="/Users/fengzhonghui/Desktop/NewStd/Lyon2015/trips.parquet",
        help="输入 Parquet 文件路径"
    )
    parser.add_argument(
        "--output_csv",
        default=None,
        help="输出 CSV 文件路径（默认与输入同目录同名，后缀 .csv）"
    )

    args = parser.parse_args()
    if args.output_csv is None:
        args.output_csv = default_output_path(args.input_parquet)

    print("[开始] Parquet -> CSV 转换")
    print(f"  - 输入: {args.input_parquet}")
    print(f"  - 输出: {args.output_csv}")

    # 优先使用 pyarrow 直接写（已对 struct/字典编码做处理）
    if not convert_with_pyarrow_direct_csv(args.input_parquet, args.output_csv):
        convert_with_pandas(args.input_parquet, args.output_csv)

if __name__ == "__main__":
    main()