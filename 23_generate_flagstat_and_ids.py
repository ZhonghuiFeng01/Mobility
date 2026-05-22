import pandas as pd
import argparse
import os
import re
from pathlib import Path

def build_mapping(excel_path: str) -> dict:
    xls = pd.read_excel(excel_path, engine="openpyxl")
    if xls.shape[1] < 2:
        raise ValueError("SvyYr.xlsx 需要至少两列用于构建映射（前缀，数字）。")
    prefix_col = xls.columns[0]
    num_col = xls.columns[1]
    mapping = {}
    for _, row in xls.iterrows():
        prefix = row[prefix_col]
        val = row[num_col]
        if pd.isna(prefix) or pd.isna(val):
            continue
        prefix_str = str(prefix).strip()
        try:
            num = int(val)
        except Exception:
            continue
        mapping[prefix_str] = num
    return mapping

def col_eq_10(df: pd.DataFrame, name: str) -> pd.Series:
    return df[name].fillna(-1).eq(10) if name in df.columns else pd.Series(False, index=df.index)

def extract_prefix_and_suffix(value):
    if pd.isna(value):
        return None, None
    s = str(value)
    # 优先使用 "_" 或 "-" 分隔，前缀取第一个片段，后缀取最后片段的末尾数字
    for sep in ["_", "-"]:
        if sep in s:
            parts = s.split(sep)
            if len(parts) >= 2:
                prefix = parts[0]
                suffix_candidate = parts[-1]
                m = re.search(r"(\d+)$", suffix_candidate)
                suffix = m.group(1) if m else suffix_candidate
                return prefix, suffix
    # 没有分隔符：按“前缀 + 末尾数字”拆分
    m2 = re.search(r"(.*?)(\d+)$", s)
    if m2:
        prefix = m2.group(1)
        suffix = m2.group(2)
        return prefix, suffix
    # 无法识别，默认后缀 0
    return s, "0"

def map_id(value, mapping: dict) -> str:
    prefix, suffix = extract_prefix_and_suffix(value)
    if prefix is None:
        return str(value)
    key = str(prefix).strip()
    num = mapping.get(key)
    if num is None:
        # 宽松匹配：去空格+大写
        key2 = key.replace(" ", "").upper()
        normalized = {str(k).replace(" ", "").upper(): v for k, v in mapping.items()}
        num = normalized.get(key2)
    if num is None:
        # 作为兜底，尝试前缀是否为原值的子串
        for k, v in mapping.items():
            if str(k) in str(value):
                num = v
                break
    if num is None:
        num = 0  # 找不到映射的前缀置 0（可按需调整策略）
    m = re.search(r"(\d+)$", str(suffix))
    suffix_num = m.group(1) if m else "0"
    return f"{num}_{suffix_num}"

def process(input_csv: str, mapping_excel: str, output_csv: str | None = None):
    df = pd.read_csv(input_csv)

    # 生成 FlagStat
    flag = col_eq_10(df, "Stat18") | col_eq_10(df, "Stat20") | col_eq_10(df, "Stat25")
    df["FlagStat"] = flag.astype(int)

    # 加载映射
    mapping = build_mapping(mapping_excel)

    # 重写 IdIndiv 和 HHid
    # if "IdIndiv" in df.columns:
    #     df["IdIndiv"] = df["IdIndiv"].apply(lambda x: map_id(x, mapping))
    # else:
    #     print("警告：缺少 IdIndiv 列，跳过该列处理")
    if "HHid" in df.columns:
        df["HHid"] = df["HHid"].apply(lambda x: map_id(x, mapping))
    else:
        print("警告：缺少 HHid 列，跳过该列处理")

    # 输出文件名：自动加 _n 后缀
    if not output_csv:
        base, ext = os.path.splitext(input_csv)
        output_csv = f"{base}_n{ext}"

    df.to_csv(output_csv, index=False)
    print(f"✓ 已生成：{output_csv}")

def derive_stat(h: int, r: int, unknown_h: int, child_codes: set[int]) -> int:
    if pd.isna(h) or pd.isna(r):
        return 20
    h = int(h)
    r = int(r)
    if r in child_codes:
        return 4
    if h == unknown_h or r == 10:
        return 20
    if h in (1, 2):
        return 1 if r == 1 else 10
    if h == 3:
        return 2 if r in (1, 2) else 10
    if h in (4, 5, 6):
        return 3 if r in (1, 2) else 10
    if h in (7, 8, 9, 10, 11, 12):
        return 5 if r == 1 else 10
    return 11

def fix_dta_stat_columns(input_dta: str, output_dta: str | None = None):
    df = pd.read_stata(input_dta)
    if all(col in df.columns for col in ["hhtype18", "refl18"]):
        df["stat18"] = [derive_stat(h, r, 26, {3, 4}) for h, r in zip(df["hhtype18"], df["refl18"])]
    if all(col in df.columns for col in ["hhtype20", "refl20"]):
        df["stat20"] = [derive_stat(h, r, 26, {3, 4}) for h, r in zip(df["hhtype20"], df["refl20"])]
    if all(col in df.columns for col in ["hhtype25", "refl25"]):
        df["stat25"] = [derive_stat(h, r, 26, {3, 4}) for h, r in zip(df["hhtype25"], df["refl25"])]
    if all(col in df.columns for col in ["stat18", "stat20", "stat25"]):
        df["flagstat"] = ((df["stat18"].fillna(-1).eq(10)) | (df["stat20"].fillna(-1).eq(10)) | (df["stat25"].fillna(-1).eq(10))).astype(int)
    if not output_dta:
        base = os.path.splitext(input_dta)[0]
        output_dta = f"{base}_fixed.dta"
    Path(os.path.dirname(output_dta)).mkdir(parents=True, exist_ok=True)
    df.to_stata(output_dta, write_index=False, version=118)
    print(f"✓ 已生成：{output_dta}")

def load_mapstatus(excel_path: str) -> pd.DataFrame:
    df = pd.read_excel(excel_path, sheet_name="Sheet1", engine="openpyxl")
    df = df.rename(columns={df.columns[0]: "_hhtype"})
    df = df.set_index("_hhtype")
    return df

def fix_dta_stat_using_mapstatus(input_dta: str, excel_path: str, output_dta: str | None = None):
    df = pd.read_stata(input_dta)
    mat = load_mapstatus(excel_path)
    def apply_map(h_col: str, r_col: str) -> pd.Series:
        vals = []
        for h, r in zip(df[h_col], df[r_col]):
            if pd.isna(h) or pd.isna(r):
                vals.append(20)
                continue
            try:
                hv = int(h)
                rv = int(r)
            except Exception:
                vals.append(20)
                continue
            if hv in mat.index and rv in mat.columns:
                v = mat.loc[hv, rv]
                try:
                    iv = int(v)
                    if iv == 0:
                        vals.append(derive_stat(h, r, 26, {3, 4}))
                    else:
                        vals.append(iv)
                except Exception:
                    vals.append(derive_stat(h, r, 26, {3, 4}))
            else:
                vals.append(derive_stat(h, r, 26, {3, 4}))
        return pd.Series(vals, index=df.index)
    if all(col in df.columns for col in ["hhtype18", "refl18"]):
        df["stat18"] = apply_map("hhtype18", "refl18")
    if all(col in df.columns for col in ["hhtype20", "refl20"]):
        df["stat20"] = apply_map("hhtype20", "refl20")
    if all(col in df.columns for col in ["hhtype25", "refl25"]):
        df["stat25"] = apply_map("hhtype25", "refl25")
    if all(col in df.columns for col in ["stat18", "stat20", "stat25"]):
        df["flagstat"] = ((df["stat18"].fillna(-1).eq(10)) | (df["stat20"].fillna(-1).eq(10)) | (df["stat25"].fillna(-1).eq(10))).astype(int)
    if not output_dta:
        base = os.path.splitext(input_dta)[0]
        output_dta = f"{base}_stat_from_mapstatus.dta"
    out_dir = os.path.dirname(output_dta) or os.path.dirname(input_dta) or os.getcwd()
    try:
        Path(out_dir).mkdir(parents=True, exist_ok=True)
    except Exception:
        fallback_dir = os.path.dirname(input_dta) or os.getcwd()
        Path(fallback_dir).mkdir(parents=True, exist_ok=True)
        output_dta = os.path.join(fallback_dir, os.path.basename(output_dta))
    df.to_stata(output_dta, write_index=False, version=118)
    print(f"✓ 已生成：{output_dta}")

def hh_label(code: int, split: int) -> str:
    m = {
        1: "Single:man",
        2: "Single:woman",
        3: "Couple:no child",
        4: f"Couple:child<={split} only",
        5: f"Couple:child>{split} only",
        6: "Couple:mixed children",
        7: f"Singleparent: father: child<={split} only",
        8: f"Singleparent: father: child>{split} only",
        9: "Singleparent: father: children mixed",
        10: f"Singleparent: mother: child<={split} only",
        11: f"Singleparent: mother: child>{split} only",
        12: "Singleparent: mother: children mixed",
        13: "Other:PR",
        14: f"Other: PR+Spouse+ Children<={split} only + someone else",
        15: f"Other: PR+spouse +children>{split} only + someone else",
        16: "Other: PR+spouse +children mixed + someone else",
        17: "Other: PR+Spouse+ someone not children",
        18: f"Other: PR+ child<={split} only",
        19: f"Other: PR+ child>{split} only",
        20: "Other: PR+children mixed",
        21: f"Other: PR+children<={split} only + someone not spouse",
        22: f"Other: PR+children>{split} only + someone not spouse",
        23: "Other: PR+children mixed + someone not spouse",
        24: "Other: PR+someone not children or spouse",
        25: "Other",
        26: "Unknown",
    }
    return m.get(int(code), "Unknown")

def refl_label(code: int, split: int) -> str:
    m = {
        1: "Reference person",
        2: "Spouse",
        3: f"Child<={split}",
        4: f"Child>{split}",
        5: "Roommate or tenant",
        6: f"Other relative <={split}",
        7: f"Other relative >{split}",
        8: f"Other non relative <={split}",
        9: f"Other non relative >{split}",
        10: "Unknown",
    }
    return m.get(int(code), "Unknown")

def load_matrix(excel_path: str, sheet_name) -> dict:
    df = pd.read_excel(excel_path, sheet_name=sheet_name, engine="openpyxl")
    df = df.rename(columns={df.columns[0]: "_household_label"})
    df = df.set_index("_household_label")
    mapping = {}
    for rlabel, row in df.iterrows():
        for clabel, val in row.items():
            if pd.isna(val):
                continue
            try:
                code = int(val)
            except Exception:
                continue
            mapping[(str(rlabel).strip(), str(clabel).strip())] = code
    return mapping

def fix_dta_stat_using_excel(input_dta: str, excel_path: str, output_dta: str | None = None):
    df = pd.read_stata(input_dta)
    mat18 = load_matrix(excel_path, "Sheet4")
    mat20 = load_matrix(excel_path, "Sheet5")
    mat25 = load_matrix(excel_path, "Sheet6")
    def apply_map(split: int, h_col: str, r_col: str, mat: dict) -> pd.Series:
        codes = []
        for h, r in zip(df[h_col], df[r_col]):
            rl = hh_label(h, split)
            cl = refl_label(r, split)
            code = mat.get((rl, cl))
            if code is None:
                code = derive_stat(h, r, 26, {3, 4})
            codes.append(code)
        return pd.Series(codes, index=df.index)
    if all(col in df.columns for col in ["hhtype18", "refl18"]):
        df["stat18"] = apply_map(18, "hhtype18", "refl18", mat18)
    if all(col in df.columns for col in ["hhtype20", "refl20"]):
        df["stat20"] = apply_map(20, "hhtype20", "refl20", mat20)
    if all(col in df.columns for col in ["hhtype25", "refl25"]):
        df["stat25"] = apply_map(25, "hhtype25", "refl25", mat25)
    if all(col in df.columns for col in ["stat18", "stat20", "stat25"]):
        df["flagstat"] = ((df["stat18"].fillna(-1).eq(10)) | (df["stat20"].fillna(-1).eq(10)) | (df["stat25"].fillna(-1).eq(10))).astype(int)
    if not output_dta:
        base = os.path.splitext(input_dta)[0]
        output_dta = f"{base}_stat_from_excel.dta"
    Path(os.path.dirname(output_dta)).mkdir(parents=True, exist_ok=True)
    df.to_stata(output_dta, write_index=False, version=118)
    print(f"✓ 已生成：{output_dta}")

def main():
    parser = argparse.ArgumentParser(description="生成 FlagStat 并按 SvyYr.xlsx 映射重写 IdIndiv/HHid 为 数字_数字 格式")
    parser.add_argument("--input_csv", default="/Users/fengzhonghui/Desktop/MOBIS/1002/1029/comprehensive_per_person_all_Dec_29_all_ages_mapped.csv")
    parser.add_argument("--mapping_excel", default="/Users/fengzhonghui/Desktop/MOBIS/1002/1030/SvyYr.xlsx")
    parser.add_argument("--output_csv", default="/Users/fengzhonghui/Desktop/MOBIS/1002/1029/comprehensive_per_person_all_Dec_29_final.csv")
    parser.add_argument("--fix_dta_input", default=None)
    parser.add_argument("--fix_dta_output", default=None)
    parser.add_argument("--excel_matrix", default=None)
    parser.add_argument("--excel_matrix_output", default=None)
    parser.add_argument("--mapstatus", default=None)
    parser.add_argument("--mapstatus_output", default=None)
    args = parser.parse_args()
    if args.fix_dta_input:
        fix_dta_stat_columns(args.fix_dta_input, args.fix_dta_output)
    elif args.excel_matrix:
        fix_dta_stat_using_excel(args.fix_dta_input or "/Users/fengzhonghui/Desktop/MOBIS/1002/1029/comprehensive_per_person_all_Dec_29_.dta",
                                 args.excel_matrix,
                                 args.excel_matrix_output)
    elif args.mapstatus:
        fix_dta_stat_using_mapstatus(args.fix_dta_input or "/Users/fengzhonghui/Desktop/MOBIS/1002/1029/comprehensive_per_person_all_Dec_29_.dta",
                                     args.mapstatus,
                                     args.mapstatus_output)
    else:
        process(args.input_csv, args.mapping_excel, args.output_csv)

if __name__ == "__main__":
    main()
