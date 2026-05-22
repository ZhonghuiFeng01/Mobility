import pandas as pd
from pathlib import Path
import numpy as np

def main():
    # 文件路径
    input_csv = "/Users/fengzhonghui/Desktop/MOBIS/1002/1029/comprehensive_per_person_all_Dec_29_age18_20.csv"
    excel_file = "/Users/fengzhonghui/Desktop/MOBIS/1002/1029/reference_household_age_cross_counts_N_Dec_29.xlsx"
    output_csv = "/Users/fengzhonghui/Desktop/MOBIS/1002/1029/comprehensive_per_person_all_Dec_29_all_ages.csv"
    
    print("正在读取Excel文件的Sheet3（25岁分界交叉表）...")
    
    # 读取Excel文件的Sheet3
    try:
        cross_tab = pd.read_excel(excel_file, sheet_name="Sheet3", index_col=0)
        print("✅ 成功读取Sheet3")
        print(f"交叉表形状: {cross_tab.shape}")
        print(f"行索引（household_type）: {cross_tab.index.tolist()}")
        print(f"列索引（reference_person_link×age）: {cross_tab.columns.tolist()}")
        
    except Exception as e:
        print(f"❌ 读取Excel文件失败: {e}")
        return
    
    print("\n正在读取输入CSV文件...")
    
    # 读取输入CSV文件
    try:
        df = pd.read_csv(input_csv)
        print(f"✅ 成功读取CSV文件，共 {len(df)} 行")
    except Exception as e:
        print(f"❌ 读取CSV文件失败: {e}")
        return
    
    # 检查必要的列是否存在（加入 region_hh_id）
    required_cols = ['household_type', 'reference_person_link', 'age', 'region_hh_id']
    missing_cols = [col for col in required_cols if col not in df.columns]
    if missing_cols:
        print(f"❌ 缺少必要的列: {missing_cols}")
        return
    
    print("\n正在处理数据...")
    
    # 从参考脚本复制映射函数和常量
    HOUSEHOLD_MAP_NUM = {
        0: "Unknown",
        1: "Single:man",
        2: "Single:woman", 
        3: "Couple:no child",
        4: "Couple:children",
        5: "Singleparent: father",
        6: "Singleparent: mother",
        7: "Other",
    }
    
    REF_LINK_NUM = {
        0: "Unknown",
        1: "Reference person",
        2: "Spouse", 
        3: "child",
        4: "Roommate or tenant",
        5: "Other relative",
        6: "Other non relative",
    }
    
    def normalize_household_type(val):
        if pd.isna(val):
            return "Unknown"
        try:
            num = int(val)
            return HOUSEHOLD_MAP_NUM.get(num, "Unknown")
        except:
            return "Unknown"
    
    def normalize_ref_link(val):
        if pd.isna(val):
            return "Unknown"
        try:
            num = int(val)
            return REF_LINK_NUM.get(num, "Unknown")
        except:
            return "Unknown"
    
    def compute_row_category(ref_link_label, age_val, split_age):
        """计算行类别（reference_person_link × age），支持动态分界"""
        if ref_link_label is None or ref_link_label == "Unknown":
            return "Unknown"
        if ref_link_label == "child":
            try:
                age_num = float(age_val)
                if pd.isna(age_val) or pd.isna(age_num):
                    return "Unknown"
                if age_num > split_age:
                    return f"Child>{split_age}"
                else:
                    return f"Child<={split_age}"
            except:
                return "Unknown"
        elif ref_link_label in ["Other relative", "Other non relative"]:
            try:
                age_num = float(age_val)
                if pd.isna(age_val) or pd.isna(age_num):
                    return "Unknown"
                if age_num > split_age:
                    return f"{ref_link_label}>{split_age}"
                else:
                    return f"{ref_link_label}<={split_age}"
            except:
                return "Unknown"
        else:
            return ref_link_label
    
    # 标准化数据
    df['household_label'] = df['household_type'].apply(normalize_household_type)
    df['ref_link_label'] = df['reference_person_link'].apply(normalize_ref_link)
    
    # 生成不同年龄分界的行标签
    # df['row_label_18'] = [compute_row_category(r, a, 18) for r, a in zip(df['ref_link_label'], df['age'])]
    # df['row_label_20'] = [compute_row_category(r, a, 20) for r, a in zip(df['ref_link_label'], df['age'])]
    df['row_label_25'] = [compute_row_category(r, a, 25) for r, a in zip(df['ref_link_label'], df['age'])]
    
    print(f"处理后的household_label唯一值: {sorted(df['household_label'].unique())}")
    # print(f"row_label_18唯一值: {sorted(df['row_label_18'].unique())}")
    # print(f"row_label_20唯一值: {sorted(df['row_label_20'].unique())}")
    print(f"row_label_25唯一值: {sorted(df['row_label_25'].unique())}")
    
    # 定义indiv_status_25的映射规则
    def assign_indiv_status(household_label, row_label):
        """
        根据household_type和reference_person_link×age的组合分配indiv_status
        规则与indiv_status_25一致（唯一区别是年龄分界），返回值∈{1,2,3,4,5,10,11,20}
        """
        # Unknown 情况
        if household_label == "Unknown" or row_label == "Unknown":
            return 20
            
        # Reference person
        if row_label == "Reference person":
            if "Single:" in household_label:
                return 1
            elif "Couple:" in household_label:
                return 2  
            elif "Singleparent:" in household_label:
                return 3
            else:
                return 10  # 其它家庭类型归入10
        
        # Spouse
        elif row_label == "Spouse":
            return 4
            
        # Children (任何年龄)
        elif "Child<=" in row_label or "Child>" in row_label:
            return 5
            
        # Other relatives 与 Roommate/Tenant
        elif "Other relative" in row_label or row_label == "Roommate or tenant":
            return 10
            
        # Other non-relatives
        elif "Other non relative" in row_label:
            return 11
            
        # 其它情况
        else:
            return 20

    # ========= 基于 region_hh_id 聚合家庭组成，并细化 Other（18/20/25）=========
    def refine_other_label_dyn(base_label, child_profile, has_reference, has_spouse, has_roommate, has_other_nonchild, n_reference):
        if base_label != "Other":
            return base_label
        has_nonchild = bool(has_roommate) or bool(has_other_nonchild)
        has_child_any = (child_profile is not None) and (child_profile != "no_child")

        # PR only
        if has_reference and (not has_spouse) and (not has_child_any) and (not has_nonchild):
            return "Other:PR"

        # PR + Spouse + Children（无 someone else）→ Couple:children 细分
        if has_reference and has_spouse and has_child_any and (not has_nonchild):
            if child_profile.startswith("child<="):
                return child_profile.replace("child<=", "Couple:child<=")
            if child_profile.startswith("child>"):
                return child_profile.replace("child>", "Couple:child>")
            if child_profile == "children mixed":
                return "Couple:mixed children"
            return "Couple:children"

        # PR + Spouse + Children + someone else（保留为 Other）
        if has_reference and has_spouse and has_child_any and has_nonchild:
            if child_profile.startswith("child<="):
                return "Other: PR+Spouse+ Children<= only + someone else"
            if child_profile.startswith("child>"):
                return "Other: PR+spouse +children> only + someone else"
            if child_profile == "children mixed":
                return "Other: PR+spouse +children mixed + someone else"
            return "Other"

        # PR + Spouse + someone not children
        if has_reference and has_spouse and (not has_child_any) and has_nonchild:
            return "Other: PR+Spouse+ someone not children"

        # PR + children only
        if has_reference and (not has_spouse) and has_child_any and (not has_nonchild):
            if child_profile.startswith("child<="):
                return "Other: PR+ child<= only"
            if child_profile.startswith("child>"):
                return "Other: PR+ child> only"
            if child_profile == "children mixed":
                return "Other: PR+children mixed"
            return "Other"

        # PR + children + someone not spouse
        if has_reference and (not has_spouse) and has_child_any and has_nonchild:
            if child_profile.startswith("child<="):
                return "Other: PR+children<= only + someone not spouse"
            if child_profile.startswith("child>"):
                return "Other: PR+children> only + someone not spouse"
            if child_profile == "children mixed":
                return "Other: PR+children mixed + someone not spouse"
            return "Other"

        # PR + someone not children or spouse
        if has_reference and (not has_spouse) and (not has_child_any) and has_nonchild:
            return "Other: PR+someone not children or spouse"

        return "Other"

    # 数值化年龄与角色标志（此处需要 ref_link_label，不能在此之前删除）
    df["_age_num"] = pd.to_numeric(df["age"], errors="coerce").fillna(-1)
    df["_is_child"] = df["ref_link_label"].eq("child")
    df["_is_reference"] = df["ref_link_label"].eq("Reference person")
    df["_is_spouse"] = df["ref_link_label"].eq("Spouse")
    df["_is_roommate"] = df["ref_link_label"].eq("Roommate or tenant")
    df["_is_other_nonchild"] = df["ref_link_label"].isin(["Other relative", "Other non relative"])


    for split in [25]:
        df[f"_is_child_le_{split}"] = df["_is_child"] & (df["_age_num"] >= 0) & (df["_age_num"] <= split)
        df[f"_is_child_gt_{split}"] = df["_is_child"] & (df["_age_num"] > split)

    hh_flags = df.groupby("region_hh_id").agg(
        has_child_le_25=("_is_child_le_25", "any"),
        has_child_gt_25=("_is_child_gt_25", "any"),
        has_reference=("_is_reference", "any"),
        has_spouse=("_is_spouse", "any"),
        has_roommate=("_is_roommate", "any"),
        has_other_nonchild=("_is_other_nonchild", "any"),
        n_reference=("_is_reference", "sum"),
    ).reset_index()

    def child_profile(le: bool, gt: bool, split: int):
        if not le and not gt:
            return "no_child"
        if le and gt:
            return "children mixed"
        return f"child<={split} only" if le else f"child>{split} only"


    hh_flags["child_profile_25"] = [child_profile(le, gt, 25) for le, gt in zip(hh_flags["has_child_le_25"], hh_flags["has_child_gt_25"])]

    df = df.merge(
        hh_flags[
            [
                "region_hh_id",
                # "child_profile_18",
                # "child_profile_20",
                "child_profile_25",
                "has_reference",
                "has_spouse",
                "has_roommate",
                "has_other_nonchild",
                "n_reference",
            ]
        ],
        on="region_hh_id",
        how="left",
    )

    # df["household_label_18"] = [...]
    # df["household_label_20"] = [...]
    df["household_label_25"] = [
        refine_other_label_dyn(h, cp, r, s, rm, onr, nr)
        for h, cp, r, s, rm, onr, nr in zip(
            df["household_label"],
            df["child_profile_25"],
            df["has_reference"],
            df["has_spouse"],
            df["has_roommate"],
            df["has_other_nonchild"],
            df["n_reference"],
        )
    ]

    if "household_label_25" not in df.columns:
        df["household_label_25"] = df["household_label"]
    else:
        df["household_label_25"] = df["household_label_25"].fillna(df["household_label"])

    print("household_label_25 已生成：")
    print(f"household_label_25 唯一值: {sorted(df['household_label_25'].unique())[:20]}")

    # === 细化函数保留，用于 25 岁细分 ===
    def refine_household_type_age_split(base_label: str, child_profile: str, split: int) -> str:
        if base_label.startswith("Couple:"):
            if child_profile == "no_child":
                return "Couple:no child"
            if child_profile.startswith("child<="):
                return f"Couple:child<={split} only"
            if child_profile.startswith("child>"):
                return f"Couple:child>{split} only"
            if child_profile == "children mixed":
                return "Couple:mixed children"
            return "Couple:children"
        if base_label.startswith("Singleparent: father"):
            if child_profile.startswith("child<="):
                return f"Singleparent: father: child<={split} only"
            if child_profile.startswith("child>"):
                return f"Singleparent: father: child>{split} only"
            if child_profile == "children mixed":
                return "Singleparent: father: children mixed"
            return "Singleparent: father"
        if base_label.startswith("Singleparent: mother"):
            if child_profile.startswith("child<="):
                return f"Singleparent: mother: child<={split} only"
            if child_profile.startswith("child>"):
                return f"Singleparent: mother: child>{split} only"
            if child_profile == "children mixed":
                return "Singleparent: mother: children mixed"
            return "Singleparent: mother"
        return base_label


    # === 生成 household_type*age25（标签对齐Sheet4，严格匹配你给出的取值）===
    def build_household_type_age25(base_label: str,
                                   refined_label_25: str,
                                   child_profile_25: str,
                                   has_reference: bool,
                                   has_spouse: bool,
                                   has_roommate: bool,
                                   has_other_nonchild: bool) -> str:
        if base_label is None or base_label == "Unknown":
            return "Unknown"
        if base_label in ["Single:man", "Single:woman"]:
            return base_label
        if base_label.startswith("Couple:"):
            return refine_household_type_age_split(base_label, child_profile_25, 25)
        if base_label.startswith("Singleparent: father"):
            return refine_household_type_age_split(base_label, child_profile_25, 25)
        if base_label.startswith("Singleparent: mother"):
            return refine_household_type_age_split(base_label, child_profile_25, 25)
        if base_label == "Other":
            has_nonchild = bool(has_roommate) or bool(has_other_nonchild)
            has_child_any = (child_profile_25 is not None) and (child_profile_25 != "no_child")
            if has_reference and (not has_spouse) and (not has_child_any) and (not has_nonchild):
                return "Other:PR"
            if has_reference and has_spouse and has_child_any and (not has_nonchild):
                if child_profile_25 == "no_child":
                    return "Couple:no child"
                if child_profile_25.startswith("child<="):
                    return "Couple:child<=25 only"
                if child_profile_25.startswith("child>"):
                    return "Couple:child>25 only"
                if child_profile_25 == "children mixed":
                    return "Couple:mixed children"
                return "Couple:children"
            if has_reference and has_spouse and has_child_any and has_nonchild:
                if child_profile_25.startswith("child<="):
                    return "Other: PR+Spouse+ Children<=25 only + someone else"
                if child_profile_25.startswith("child>"):
                    return "Other: PR+spouse +children>25 only + someone else"
                if child_profile_25 == "children mixed":
                    return "Other: PR+spouse +children mixed + someone else"
                return "Other"
            if has_reference and has_spouse and (not has_child_any) and has_nonchild:
                return "Other: PR+Spouse+ someone not children"
            if has_reference and (not has_spouse) and has_child_any and (not has_nonchild):
                if child_profile_25.startswith("child<="):
                    return "Other: PR+ child<=25 only"
                if child_profile_25.startswith("child>"):
                    return "Other: PR+ child>25 only"
                if child_profile_25 == "children mixed":
                    return "Other: PR+children mixed"
                return "Other"
            if has_reference and (not has_spouse) and has_child_any and has_nonchild:
                if child_profile_25.startswith("child<="):
                    return "Other: PR+children<=25 only + someone not spouse"
                if child_profile_25.startswith("child>"):
                    return "Other: PR+children>25 only + someone not spouse"
                if child_profile_25 == "children mixed":
                    return "Other: PR+children mixed + someone not spouse"
                return "Other"
            if has_reference and (not has_spouse) and (not has_child_any) and has_nonchild:
                return "Other: PR+someone not children or spouse"
            return "Other"
        return refined_label_25

    df["household_type_age25"] = [
        build_household_type_age25(b, h25, cp25, r, s, rm, onr)
        for b, h25, cp25, r, s, rm, onr in zip(
            df["household_label"],
            df["household_label_25"],
            df["child_profile_25"],
            df["has_reference"],
            df["has_spouse"],
            df["has_roommate"],
            df["has_other_nonchild"],
        )
    ]
    print("household_type*age25 唯一值示例:", sorted(df["household_type_age25"].unique())[:30])

    # 生成 reference_person_link*age25（直接使用 row_label_25）
    df["reference_person_link_age25"] = df["row_label_25"]
    print("reference_person_link*age25 唯一值示例:", sorted(df["reference_person_link_age25"].unique()))

    # === 结合两个交叉变量生成 indiv_status_25，直接从Excel Sheet4查表 ===
    def assign_indiv_status_from_excel(household_type, reference_person_link, cross_tab):
        """
        直接从Excel Sheet4查表获取indiv_status值
        """
        try:
            # 处理缺失值
            if pd.isna(household_type) or pd.isna(reference_person_link):
                return 20
            if household_type == "Unknown" or reference_person_link == "Unknown":
                return 20
                
            # 从交叉表中查找对应的值
            if household_type in cross_tab.index and reference_person_link in cross_tab.columns:
                value = cross_tab.loc[household_type, reference_person_link]
                if pd.isna(value):
                    return 20
                return int(value)
            else:
                # 如果在交叉表中找不到对应的组合，返回20（Unknown）
                return 20
        except:
            return 20
    
    df["indiv_status_25"] = [
        assign_indiv_status_from_excel(h25, r25, cross_tab)
        for h25, r25 in zip(df["household_type_age25"], df["reference_person_link_age25"])
    ]
    print("\nindiv_status_25分布:")
    print(df["indiv_status_25"].value_counts().sort_index())
    
    # 验证一些关键映射
    print("\n=== 验证关键映射关系 ===")
    test_cases = [
        ("Couple:mixed children", "Child<=25"),
        ("Single:man", "Reference person"),
        ("Couple:no child", "Spouse"),
        ("Singleparent: mother: child<=25 only", "Child<=25"),
    ]
    
    for household, person_link in test_cases:
        if household in cross_tab.index and person_link in cross_tab.columns:
            expected_value = cross_tab.loc[household, person_link]
            print(f"{household} × {person_link} = {expected_value}")
        else:
            print(f"{household} × {person_link} = 未找到对应映射")

    # 删除临时列（仅保留需要输出的列）
    drop_cols = [
        'household_label',
        'ref_link_label',
        'row_label_25',
        'household_label_25',
        'child_profile_25',
        'has_reference', 'has_spouse', 'has_roommate', 'has_other_nonchild', 'n_reference',
        '_age_num', '_is_child', '_is_reference', '_is_spouse', '_is_roommate', '_is_other_nonchild',
        '_is_child_le_25', '_is_child_gt_25',
    ]
    df.drop(columns=[c for c in drop_cols if c in df.columns], inplace=True)

    # 保存到CSV
    print(f"\n正在保存到: {output_csv}")
    try:
        df.to_csv(output_csv, index=False)
        print(f"✅ 成功保存，共 {len(df)} 行。输出列包含 household_type_age25、reference_person_link_age25、indiv_status_25")
        print(f"输出文件: {output_csv}")
    except Exception as e:
        print(f"❌ 保存失败: {e}")
        return
    return

if __name__ == "__main__":
    main()