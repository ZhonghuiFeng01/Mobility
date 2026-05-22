#!/usr/bin/env python3
import argparse
import os
import json
import sys
from typing import Optional

import pyarrow as pa
import pyarrow.parquet as pq
import pyarrow.csv as pacsv
import pyarrow.compute as pc


def _flatten_structs(table: pa.Table) -> pa.Table:
    # 递归平铺所有 struct 列
    while any(pa.types.is_struct(f.type) for f in table.schema):
        table = table.flatten()
    return table


def _normalize_table_for_csv(table: pa.Table) -> pa.Table:
    """
    - 平铺 struct 列
    - 解码字典编码列为字符串
    - 将 list 列转换为 JSON 字符串
    - 将 binary 列转换为字符串
    """
    table = _flatten_structs(table)
    new_columns = []
    new_names = table.column_names

    for i, field in enumerate(table.schema):
        col = table.column(i)

        if pa.types.is_dictionary(field.type):
            # 解码字典为原始值，再统一转换为字符串
            decoded = pc.dictionary_decode(col)
            if not pa.types.is_string(decoded.type):
                decoded = pc.cast(decoded, pa.string())
            new_columns.append(decoded)

        elif pa.types.is_list(field.type) or pa.types.is_large_list(field.type):
            # 将 list 转为 JSON 字符串（逐批处理，控制内存）
            pylist = col.to_pylist()
            json_list = [json.dumps(v, ensure_ascii=False) if v is not None else None for v in pylist]
            new_columns.append(pa.array(json_list, type=pa.string()))

        elif pa.types.is_binary(field.type) or pa.types.is_large_binary(field.type):
            # 将二进制列转换为字符串（假定UTF-8；若非UTF-8可能会失败）
            casted = pc.cast(col, pa.string())
            new_columns.append(casted)

        else:
            # 其他类型直接保留
            new_columns.append(col)

    return pa.Table.from_arrays(new_columns, names=new_names)


def convert_parquet_to_csv_stream(input_parquet: str, output_csv: str, batch_rows: int = 100_000) -> None:
    """
    使用 PyArrow 流式读取 Parquet 并逐批写入 CSV。
    对每个批次的 Arrow Table 进行规范化处理，以避免 struct/dictionary/list 等类型导致的转换失败。
    """
    if not os.path.exists(input_parquet):
        raise FileNotFoundError(f"Input parquet not found: {input_parquet}")

    os.makedirs(os.path.dirname(output_csv), exist_ok=True)

    pf = pq.ParquetFile(input_parquet)

    # 打开输出文件句柄
    with open(output_csv, "wb") as f_out:
        first_batch = True

        for batch in pf.iter_batches(batch_size=batch_rows):
            table = pa.Table.from_batches([batch])
            table = _normalize_table_for_csv(table)

            # 仅首批写表头
            write_opts = pacsv.WriteOptions(include_header=first_batch)
            pacsv.write_csv(table, f_out, write_options=write_opts)
            first_batch = False


def convert_with_pandas_fallback(input_parquet: str, output_csv: str, chunksize: int = 100_000) -> None:
    """
    回退方案：使用 pandas + fastparquet 引擎（若已安装）。
    逐块写入 CSV。
    """
    try:
        import pandas as pd
    except ImportError:
        raise RuntimeError("pandas 未安装，请先安装：pip install pandas")

    try:
        # 优先使用 fastparquet
        df_iter = pd.read_parquet(input_parquet, engine="fastparquet", columns=None)  # fastparquet 不支持 iterator
        # 如果能一次性读入，直接写出
        df_iter.to_csv(output_csv, index=False)
        return
    except Exception as e_fast:
        # 再尝试 pyarrow 引擎 + 分块
        try:
            df = pd.read_parquet(input_parquet, engine="pyarrow")
            # 分块写出
            os.makedirs(os.path.dirname(output_csv), exist_ok=True)
            df.to_csv(output_csv, index=False)
            return
        except Exception as e_pa:
            raise RuntimeError(
                f"pandas 转换失败。\nfastparquet 错误: {e_fast}\npyarrow 错误: {e_pa}\n"
                f"建议安装 fastparquet: pip install fastparquet"
            )


def main():
    default_input = "/Users/fengzhonghui/Desktop/MOBIS/1002/1029/all.household.trips.with_persons.with_tuu_home.parquet"
    default_output = "/Users/fengzhonghui/Desktop/MOBIS/1002/1104/all.household.trips.with_persons.with_tuu_home.csv"

    parser = argparse.ArgumentParser(description="Convert Parquet to CSV with robust normalization.")
    parser.add_argument("--input", "-i", default=default_input, help="Input Parquet file path")
    parser.add_argument("--output", "-o", default=default_output, help="Output CSV file path")
    parser.add_argument("--batch-rows", type=int, default=100_000, help="Rows per batch for streaming conversion")
    parser.add_argument("--fallback", action="store_true", help="Force using pandas fallback")
    args = parser.parse_args()

    try:
        if args.fallback:
            print("[信息] 使用 pandas 回退路径进行转换")
            convert_with_pandas_fallback(args.input, args.output)
        else:
            print("[信息] 使用 PyArrow 流式转换并规范化复杂类型")
            convert_parquet_to_csv_stream(args.input, args.output, batch_rows=args.batch_rows)
        print(f"[完成] 已输出 CSV 到: {args.output}")
    except Exception as e:
        print(f"[警告] PyArrow 转换失败，尝试使用 pandas 回退。错误: {e}", file=sys.stderr)
        try:
            convert_with_pandas_fallback(args.input, args.output)
            print(f"[完成] 回退成功，已输出 CSV 到: {args.output}")
        except Exception as e2:
            print(f"[失败] 回退也失败: {e2}", file=sys.stderr)
            sys.exit(1)


if __name__ == "__main__":
    main()