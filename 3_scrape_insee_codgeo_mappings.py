#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
从INSEE网站抓取CODGEO映射关系
读取failed_codgeos_detailed.csv第一列的INSEE代码，
访问对应的INSEE页面获取新的CODGEO，
输出格式：'旧代码': '新代码'
"""

import pandas as pd
import requests
from bs4 import BeautifulSoup
import time
import re
from urllib.parse import urljoin
import os
from pathlib import Path

def get_insee_page_content(insee_code):
    """
    获取INSEE页面内容
    """
    if insee_code == 'None' or pd.isna(insee_code):
        return None, None
    
    # 构建URL
    url = f"https://www.insee.fr/fr/statistiques/2011101?geo=COM-{insee_code}"
    
    try:
        # 设置请求头，模拟浏览器访问
        headers = {
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'fr-FR,fr;q=0.9,en;q=0.8',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
        }
        
        print(f"正在访问: {url}")
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        
        return response.text, url
        
    except requests.exceptions.RequestException as e:
        print(f"❌ 访问 {insee_code} 失败: {e}")
        return None, url

def extract_new_codgeo_from_content(html_content, original_insee):
    """
    从HTML内容中提取新的CODGEO
    """
    if not html_content:
        return None
    
    try:
        soup = BeautifulSoup(html_content, 'html.parser')
        
        # 方法1: 查找融合信息文本
        # 寻找包含"commune déléguée"或"commune nouvelle"的文本
        text_content = soup.get_text()
        
        # 正则表达式匹配模式
        patterns = [
            # 匹配 "devient commune déléguée au sein de ... (XXXXX)"
            r'devient commune déléguée au sein de[^(]*\((\d{5})\)',
            # 匹配 "fusion.*commune nouvelle.*\((\d{5})\)"
            r'fusion.*commune nouvelle.*\((\d{5})\)',
            # 匹配 "rattachée à.*\((\d{5})\)"
            r'rattachée à[^(]*\((\d{5})\)',
            # 匹配 "intégrée à.*\((\d{5})\)"
            r'intégrée à[^(]*\((\d{5})\)',
            # 匹配任何5位数字在括号中
            r'[^0-9](\d{5})[^0-9].*commune nouvelle',
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, text_content, re.IGNORECASE | re.DOTALL)
            if matches:
                new_codgeo = matches[0]
                if new_codgeo != original_insee:  # 确保不是原来的代码
                    print(f"  ✓ 找到新CODGEO: {original_insee} -> {new_codgeo}")
                    return new_codgeo
        
        # 方法2: 查找标题中的信息
        title = soup.find('title')
        if title:
            title_text = title.get_text()
            # 从标题中提取5位数字
            title_matches = re.findall(r'\((\d{5})\)', title_text)
            if title_matches:
                new_codgeo = title_matches[0]
                if new_codgeo != original_insee:
                    print(f"  ✓ 从标题找到新CODGEO: {original_insee} -> {new_codgeo}")
                    return new_codgeo
        
        # 方法3: 查找页面中的其他5位数字代码
        all_codes = re.findall(r'\b(\d{5})\b', text_content)
        unique_codes = list(set(all_codes))
        
        # 移除原始代码
        if original_insee in unique_codes:
            unique_codes.remove(original_insee)
        
        # 如果只有一个其他代码，可能就是新代码
        if len(unique_codes) == 1:
            new_codgeo = unique_codes[0]
            print(f"  ? 可能的新CODGEO: {original_insee} -> {new_codgeo}")
            return new_codgeo
        
        print(f"  ❌ 未找到明确的新CODGEO for {original_insee}")
        return None
        
    except Exception as e:
        print(f"  ❌ 解析HTML失败 for {original_insee}: {e}")
        return None

def main():
    print("🔍 从INSEE网站抓取CODGEO映射关系")
    print("=" * 80)
    
    # 输入文件路径
    input_file = "/Users/fengzhonghui/Desktop/MOBIS/1002/failed_mappings_analysis/failed_codgeos_detailed.csv"
    output_dir = "/Users/fengzhonghui/Desktop/MOBIS/1002/insee_mappings"
    
    # 创建输出目录
    os.makedirs(output_dir, exist_ok=True)
    
    # 输出文件路径
    output_file = os.path.join(output_dir, "insee_codgeo_mappings.txt")
    log_file = os.path.join(output_dir, "scraping_log.txt")
    
    # 检查输入文件是否存在
    if not os.path.exists(input_file):
        print(f"❌ 输入文件不存在: {input_file}")
        return
    
    # 读取CSV文件
    print(f"📖 读取输入文件: {input_file}")
    try:
        # 指定codgeo列为字符串类型，避免被当作浮点数
        df = pd.read_csv(input_file, dtype={'codgeo': str})
        print(f"✓ 成功读取 {len(df)} 行数据")
    except Exception as e:
        print(f"❌ 读取CSV文件失败: {e}")
        return
    
    # 获取第一列的INSEE代码
    if 'codgeo' not in df.columns:
        print(f"❌ 未找到'codgeo'列")
        return
    
    insee_codes = df['codgeo'].dropna().unique()
    # 过滤掉'None'值，并确保是字符串格式，去掉可能的.0后缀
    insee_codes = []
    for code in df['codgeo'].dropna().unique():
        if code != 'None' and str(code) != 'nan':
            # 如果是浮点数格式（如69144.0），转换为整数字符串
            if isinstance(code, str) and code.endswith('.0'):
                code = code[:-2]
            elif isinstance(code, float) and code.is_integer():
                code = str(int(code))
            else:
                code = str(code)
            insee_codes.append(code)
    
    # 去重
    insee_codes = list(set(insee_codes))
    
    print(f"✓ 发现 {len(insee_codes)} 个唯一的INSEE代码")
    
    # 开始抓取
    mappings = []
    failed_codes = []
    
    with open(log_file, 'w', encoding='utf-8') as log:
        log.write("INSEE CODGEO映射抓取日志\n")
        log.write("=" * 50 + "\n")
        log.write(f"开始时间: {time.strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        
        for i, insee_code in enumerate(insee_codes, 1):
            print(f"\n📊 进度: {i}/{len(insee_codes)} - 处理 {insee_code}")
            log.write(f"处理 {insee_code}:\n")
            
            # 获取页面内容
            html_content, url = get_insee_page_content(insee_code)
            log.write(f"  URL: {url}\n")
            
            if html_content:
                # 提取新的CODGEO
                new_codgeo = extract_new_codgeo_from_content(html_content, insee_code)
                log.write(f"  提取结果: {new_codgeo}\n")
                
                if new_codgeo:
                    mapping_entry = f"'{insee_code}': '{new_codgeo}'"
                    mappings.append(mapping_entry)
                    log.write(f"  结果: {insee_code} -> {new_codgeo}\n")
                    print(f"  ✅ 成功: {mapping_entry}")
                else:
                    failed_codes.append(insee_code)
                    log.write(f"  结果: 未找到映射\n")
                    print(f"  ❌ 未找到映射")
            else:
                failed_codes.append(insee_code)
                log.write(f"  结果: 页面访问失败\n")
                print(f"  ❌ 页面访问失败")
            
            log.write("\n")
            
            # 添加延迟，避免过于频繁的请求
            if i < len(insee_codes):  # 不是最后一个
                time.sleep(2)  # 等待2秒
    
    # 保存结果
    print(f"\n{'='*80}")
    print(f"📋 抓取完成！")
    print(f"{'='*80}")
    
    print(f"✅ 成功映射: {len(mappings)} 个")
    print(f"❌ 失败: {len(failed_codes)} 个")
    
    # 写入映射结果
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("# INSEE CODGEO映射关系\n")
        f.write(f"# 生成时间: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"# 总共处理: {len(insee_codes)} 个代码\n")
        f.write(f"# 成功映射: {len(mappings)} 个\n")
        f.write(f"# 失败: {len(failed_codes)} 个\n\n")
        
        if mappings:
            f.write("# 成功的映射关系:\n")
            for mapping in mappings:
                f.write(f"{mapping},\n")
        
        if failed_codes:
            f.write(f"\n# 失败的代码 ({len(failed_codes)} 个):\n")
            for code in failed_codes:
                f.write(f"# {code}\n")
    
    print(f"\n📁 输出文件:")
    print(f"  📄 映射结果: {output_file}")
    print(f"  📋 详细日志: {log_file}")
    
    # 显示部分结果
    if mappings:
        print(f"\n✅ 成功的映射示例:")
        for mapping in mappings[:5]:  # 显示前5个
            print(f"  {mapping}")
        if len(mappings) > 5:
            print(f"  ... 还有 {len(mappings) - 5} 个映射")
    
    if failed_codes:
        print(f"\n❌ 失败的代码:")
        for code in failed_codes[:10]:  # 显示前10个
            print(f"  {code}")
        if len(failed_codes) > 10:
            print(f"  ... 还有 {len(failed_codes) - 10} 个失败")

if __name__ == "__main__":
    main()