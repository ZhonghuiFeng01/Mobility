#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
批量为所有数据集的household.parquet文件添加TUU_HOME列
基于home_insee变量进行TUU映射
输出格式：{数据集名称}.households.tuu_home.parquet
输出位置：/Users/fengzhonghui/Desktop/Mobisurvstd/tuu_home_mapping_all
"""

import pandas as pd
import numpy as np
import os
from pathlib import Path
import time

def read_parquet_safe(file_path):
    """
    安全读取parquet文件，支持多种引擎和方法
    """
    print(f"正在读取: {file_path}")
    
    # 方法1: 尝试使用polars（最快）
    try:
        import polars as pl
        df_pl = pl.read_parquet(file_path)
        df = df_pl.to_pandas()
        print("✓ 使用polars成功读取")
        return df
    except Exception as e:
        print(f"polars读取失败: {e}")
    
    # 方法2: 尝试使用pandas默认引擎
    try:
        df = pd.read_parquet(file_path)
        print("✓ 使用pandas默认引擎成功读取")
        return df
    except Exception as e:
        print(f"pandas默认引擎读取失败: {e}")
    
    # 方法3: 尝试使用pyarrow引擎
    try:
        df = pd.read_parquet(file_path, engine='pyarrow')
        print("✓ 使用pyarrow引擎成功读取")
        return df
    except Exception as e:
        print(f"pyarrow引擎读取失败: {e}")
    
    # 方法4: 尝试使用fastparquet引擎
    try:
        df = pd.read_parquet(file_path, engine='fastparquet')
        print("✓ 使用fastparquet引擎成功读取")
        return df
    except Exception as e:
        print(f"fastparquet引擎读取失败: {e}")
    
    # 方法5: 尝试使用pyarrow直接读取并处理字典编码
    try:
        import pyarrow.parquet as pq
        table = pq.read_table(file_path)
        # 将字典编码列转换为字符串
        for i, field in enumerate(table.schema):
            if hasattr(field.type, 'value_type'):
                table = table.set_column(i, field.name, table.column(i).cast('string'))
        df = table.to_pandas()
        print("✓ 使用pyarrow处理字典编码成功读取")
        return df
    except Exception as e:
        print(f"pyarrow字典编码处理失败: {e}")
    
    raise Exception("所有parquet读取方法都失败了")

def read_excel_smart(file_path, sheet_name=None):
    """
    智能读取Excel文件，自动处理标题行和列名
    """
    print(f"正在读取Excel文件: {file_path}")
    if sheet_name:
        print(f"工作表: {sheet_name}")
    
    # 尝试不同的跳过行数
    for skip_rows in [0, 1, 2, 3]:
        try:
            if sheet_name:
                df = pd.read_excel(file_path, sheet_name=sheet_name, skiprows=skip_rows)
            else:
                df = pd.read_excel(file_path, skiprows=skip_rows)
            
            print(f"✓ 跳过前{skip_rows}行读取成功，数据形状: {df.shape}")
            
            # 智能检测和清理列名
            if len(df.columns) >= 2:
                # 检查是否有明显的列名行
                for idx in range(min(5, len(df))):
                    row = df.iloc[idx]
                    if any(str(val).lower() in ['codgeo', 'insee', 'tuu', 'tuu2020'] for val in row.values if pd.notna(val)):
                        print(f"在第{idx}行发现可能的列名")
                        # 使用这一行作为列名
                        new_columns = [str(val) if pd.notna(val) else f'col_{i}' for i, val in enumerate(row.values)]
                        df.columns = new_columns
                        df = df.iloc[idx+1:].reset_index(drop=True)
                        break
                
                # 如果按列名找不到，尝试按位置推断
                if not any('codgeo' in str(col).lower() or 'insee' in str(col).lower() for col in df.columns):
                    if len(df.columns) >= 2:
                        # 假设第一列是地理编码，最后一列是TUU
                        col_names = ['codgeo'] + [f'col_{i}' for i in range(1, len(df.columns)-1)] + ['tuu2020']
                        df.columns = col_names
                
                # 清理数据
                df = df.dropna(how='all')  # 删除全空行
                
                # 确保有codgeo和tuu2020列
                if 'codgeo' in df.columns and 'tuu2020' in df.columns:
                    df = df[['codgeo', 'tuu2020']].copy()
                    df = df.dropna(subset=['codgeo'])  # 删除codgeo为空的行
                    return df
                    
        except Exception as e:
            continue
    
    raise Exception("无法成功读取Excel文件")

def create_home_codgeo_column(household_df):
    """
    基于home_insee创建home_codgeo列
    应用与原脚本相同的INSEE到CODGEO映射规则
    """
    result_df = household_df.copy()
    
    # 确保home_insee列存在
    if 'home_insee' not in household_df.columns:
        print("❌ household数据中缺少home_insee列")
        return result_df
    
    # 初始化home_codgeo列
    result_df['home_codgeo'] = result_df['home_insee'].astype(str)
    
    # 定义具体的映射规则（包含所有batch的完整映射）
    specific_mappings = {
        # 原有映射规则
        '74110': '74118',
        '74011': '74010',
        '74268': '74010', 
        '74093': '74010',
        '74181': '74112',
        '01091': '01033',
        '01205': '01033',
        '74182': '74010',
        '74217': '74010',
        '74120': '74282',
        '74022': '74282',
        '74204': '74282',
        '74245': '74282',
        '85060': '85194',
        '85166': '85194',
        '50173': '50129',
        '50602': '50129',
        '50416': '50129',
        '50203': '50129',
        '50516': '50025',
        '42000': '42018',
        '29149': '29076',
        '91182': '91228',
        '49004': '49307',
        '69000': '69123',
        '50611': '50041',
        '49106': '49307',
        '49042': '49307',
        '49238': '49323',
        '35129': '35176',
        '49289': '49298',
        '49019': '49307',
        '85069': '85008',
        '38021': '38225',
        '50485': '50099',
        '77491': '77316',
        '49337': '49377',
        '22367': '22251',
        '50386': '50041',
        '49290': '49167',
        '49117': '49307',
        '49317': '49050',
        '49318': '49050',
        '50620': '50041',
        '50460': '50041',
        '49196': '49200',
        '35267': '36257',
        '27549': '27467',
        '85043': '85213',
        '77166': '77316',
        '49363': '49050',
        '22123': '22050',
        '50220': '50041',
        '43000': '43157',
        '50187': '50041',
        '50623': '50041',
        '50558': '50236',
        '35341': '35004',
        '35303': '35004',
        '38367': '38395',
        
        # Batch2映射规则
        '85279': '85019',
        '85307': '85001',
        '67512': '67372',
        '01154': '01130',
        '50001': '50041',
        '49078': '49050',
        '86056': '86123',
        '27092': '27062',
        '78251': '78551',
        '38534': '38253',
        '49001': '49050',
        '22007': '22055',
        '49032': '49307',
        '50163': '50041',
        '50581': '50546',
        '49242': '49200',
        '38435': '38395',
        '86166': '86123',
        '50127': '50523',
        '50020': '50041',
        '50545': '50546',
        '61496': '61474',
        '67014': '67418',
        '86219': '86019',
        '86060': '86281',
        '35293': '35282',
        '50605': '50419',
        '29203': '29021',
        '50257': '50041',
        '50515': '50484',
        '76674': '76034',
        '86146': '86115',
        '67374': '67495',
        '50242': '50041',
        '50644': '50484',
        '86030': '86281',
        '35113': '35004',
        '50438': '50550',
        '50427': '50523',
        '85271': '85292',
        '50470': '50564',
        '50160': '50412',
        '50123': '50239',
        '50343': '50236',
        '50477': '50041',
        '50646': '50082',
        
        # Batch3映射规则
        '50503': '50412',
        '27607': '27263',
        '61428': '61463',
        '61174': '61339',
        '50287': '50546',
        '49186': '49050',
        '35112': '35062',
        '85037': '85289',
        '50255': '50419',
        '50458': '50099',
        '38305': '38292',
        '27648': '27412',
        '50015': '50272',
        '50014': '50215',
        '35269': '35282',
        '22038': '22206',
        '50131': '50260',
        '49159': '49174',
        '35100': '35163',
        '76659': '76164',
        '76248': '76146',
        '50573': '50215',
        '61201': '61145',
        '35083': '35191',
        '50348': '50099',
        '50224': '50601',
        '50449': '50550',
        '50089': '50099',
        '21213': '21452',
        '27244': '27085',
        '67297': '67539',
        '76127': '76146',
        '50622': '50550',
        '50631': '50099',
        '27084': '27105',
        '50211': '50142',
        '57722': '57578',
        '50153': '50400',
        '35147': '35308',
        '37120': '37232',
        '72082': '72308',
        '35254': '35069',
        '50248': '50409',
        '61009': '61474',
        
        # Batch4映射规则
        '50180': '50592',
        '49321': '49160',
        '50600': '50041',
        '38302': '38073',
        '38121': '38479',
        '35348': '35282',
        '35301': '35184',
        '50213': '50546',
        '50057': '50041',
        '76080': '76258',
        '50223': '50419',
        '50080': '50099',
        '61083': '61474',
        '49084': '49163',
        '49327': '49050',
        '27416': '27198',
        '27268': '27447',
        '50418': '50082',
        '37227': '37232',
        '61355': '61145',
        '50441': '50492',
        '35323': '35191',
        '50189': '50436',
        '49185': '49163',
        '50520': '50082',
        '21486': '21352',
        '38125': '38456',
        '76701': '76476',
        '57184': '57021',
        '86071': '86281',
        '50385': '50041',
        '85052': '85152',
        '68319': '68320',
        '61106': '61339',
        '50154': '50487',
        '49115': '49050',
        '57523': '57482',
        '67496': '67372',
        
        # Batch5映射规则
        '50465': '50095',
        '50339': '50388',
        '50018': '50487',
        '50354': '50215',
        '61161': '61474',
        '50132': '50168',
        '50358': '50417',
        '50534': '50099',
        '14185': '14514',
        '35209': '35069',
        '76191': '76034',
        '37135': '37021',
        '27657': '27089',
        '61470': '61153',
        '50630': '50410',
        '50320': '50197',
        '50524': '50550',
        '61172': '61228',
        '49025': '49163',
        '50625': '50582',
        '68108': '68240',
        '50323': '50260',
        '50280': '50292',
        '50497': '50273',
        '61354': '61339',
        '50116': '50565',
        '50061': '50215',
        '50119': '50431',
        '50244': '50419',
        '50627': '50487',
        '50586': '50236',
        '50642': '50400',
        '50595': '50209',
        '38274': '38479',
        '76607': '76258',
        '76713': '76476',
        '79328': '79334',
        
        # Batch6映射规则
        '79247': '79078',
        '67469': '67004',
        '50381': '50359',
        '50319': '50139',
        '35011': '35292',
        '61340': '61339',
        '50009': '50565',
        '01312': '01426',
        '50191': '50523',
        '21507': '21183',
        '38025': '38284',
        '76031': '76476',
        '27131': '27425',
        '79033': '79078',
        '22357': '22209',
        '27626': '27089',
        '27506': '27011',
        '50140': '50419',
        '50056': '50359',
        '50329': '50391',
        '61364': '61339',
        '61509': '61341',
        '50434': '50565',
        '61177': '61486',
        '61378': '61339',
        '50204': '50236',
        '50063': '50236',
        '49103': '49248',
        '25027': '25245',
        '50212': '50400',
        '38016': '38479',
        '85027': '85146',
        '27223': '27085',
        '22154': '22093',
        '85053': '85289',
        '50293': '50391',
        '50337': '50487',
        '50245': '50591',
        '61383': '61228',
        '50380': '50492',
        
        # Batch7映射规则
        '61157': '61474',
        '49091': '49050',
        '73143': '73290',
        '50249': '50099',
        '50073': '50041',
        '76089': '76289',
        '22191': '22046',
        '37209': '37254',
        '85041': '85292',
        '61027': '61153',
        '49177': '49069',
        '01172': '01095',
        '86188': '86082',
        '14717': '14762',
        '50583': '50197',
        '50037': '50260',
        '50133': '50391',
        '50414': '50492',
        '50043': '50260',
        '61025': '61211',
        '61285': '61194',
        '50404': '50444',
        '50075': '50601',
        '50035': '50236',
        '49065': '49080',
        '49265': '49292',
        '22173': '22093',
        '21513': '21178',
        '95259': '95040',
        '85030': '85084',
        '85150': '85197',
        '85272': '85197',
        '76044': '76258',
        '61468': '61194',
        '61236': '61153',
        '55164': '55537',
        
        # Batch8映射规则
        '50325': '50431',
        '61175': '61341',
        '61377': '61486',
        '50355': '50565',
        '61231': '61228',
        '27637': '27105',
        '61270': '61339',
        '49128': '49018',
        '49066': '49345',
        '49044': '49228',
        '49276': '49244',
        '49191': '49086',
        '85224': '85146',
        '50103': '50523',
        '50171': '50041',
        '60475': '60682',
        '77299': '77316',
        '78503': '78320',
        '38262': '38439',
        '76078': '76258',
        '79219': '79334',
        '68206': '68012',
        '68070': '68056',
        '22100': '22219',
        '37102': '37123',
        '61431': '61483',
        '50202': '50601',
        '50318': '50260',
        '79173': '79174',
        '50301': '50197',
        '61179': '61339',
        '72318': '72137',
        '50128': '50393',
        '61249': '61375',
        '61135': '61096',
        '50007': '50550',
        '61004': '61168',
        '50640': '50487',
        
        # Batch9映射规则
        '50440': '50639',
        '61057': '61474',
        '14727': '14035',
        '61403': '61294',
        '50544': '50236',
        '72384': '72071',
        '50254': '50591',
        '50635': '50492',
        '61315': '61474',
        '61410': '61486',
        '50557': '50090',
        '49251': '49200',
        '49139': '49194',
        '49279': '49149',
        '49322': '49029',
        '49239': '49023',
        '49346': '49261',
        '53254': '53136',
        '01144': '01025',
        '50333': '50400',
        '50170': '50523',
        '50107': '50099',
        '50375': '50142',
        '50005': '50400',
        '21621': '21623',
        '77028': '77433',
        '77399': '77504',
        '76639': '76258',
        '76525': '76258',
        '79327': '79185',
        '86231': '86247',
        '35053': '35220',
        '14388': '14762',
        '76742': '76164',
        '16355': '16097',
        '67158': '67539',
        '67439': '67202',
        '67402': '67372',
        '49145': '49218',
        '67041': '67004',
        '73167': '73235',
        '61127': '61153',
        '50012': '50267',
        '50494': '50359',
        
        # Batch10映射规则
        '14523': '14174',
        '61154': '61196',
        '61513': '61486',
        '50284': '50410',
        '61223': '61486',
        '14585': '14174',
        '61477': '61474',
        '50316': '50363',
        '50308': '50550',
        '50179': '50591',
        '53205': '53161',
        '61155': '61324',
        '49179': '49301',
        '49199': '49092',
        '49212': '49244',
        '49108': '49183',
        '49153': '49092',
        '49169': '49092',
        '49316': '49218',
        '49204': '49244',
        '49154': '49261',
        '49227': '49086',
        '49198': '49125',
        '50010': '50099',
        '50051': '50523',
        '50614': '50082',
        '91222': '91390',
        '27402': '27447',
        '38306': '38163',
        '85048': '85302',
        '85217': '85146',
        '76267': '76289',
        '14164': '14349',
        '54342': '54099',
        '79318': '79285',
        '35048': '35168',
        '35344': '35308',
        '76444': '76289',
        '27093': '27090',
        '27344': '27062',
        '22151': '22093',
        '67207': '67539',
        '49074': '49092',
        
        # Batch11映射规则
        '14423': '14098',
        '14442': '14726',
        '79043': '79014',
        '22303': '22046',
        '50608': '50139',
        '14730': '14762',
        '14549': '14726',
        '14192': '14658',
        '61131': '61474',
        '14129': '14061',
        '14235': '14281',
        '14109': '14098',
        '14432': '14475',
        '14417': '14658',
        '61019': '61474',
        '14583': '14576',
        '61417': '61375',
        '50415': '50273',
        '61441': '61153',
        '61033': '61211',
        '14296': '14658',
        '49116': '49018',
        '61058': '61007',
        '50100': '50487',
        '72301': '72023',
        '50638': '50359',
        '49296': '49126',
        '49313': '49218',
        '49037': '49331',
        '49119': '49220',
        '49097': '49018',
        '49256': '49345',
        '49282': '49125',
        '49197': '49228',
        '49229': '49331',
        '49071': '49092',
        '49083': '49218',
        '49049': '49138',
        '49225': '49092',
        '49133': '49345',
        '49151': '49023',
        '49181': '49003',
        
        # Batch12映射规则
        '49052': '49228',
        '49034': '49244',
        '49249': '49367',
        '49309': '49248',
        '73158': '73010',
        '01039': '01138',
        '25282': '25060',
        '39069': '39485',
        '50432': '50142',
        '50636': '50099',
        '50250': '50400',
        '77170': '77316',
        '95282': '95169',
        '27262': '27213',
        '05005': '05118',
        '85180': '85090',
        '85107': '85146',
        '49273': '49301',
        '14373': '14475',
        '27253': '27425',
        '59154': '59588',
        '79168': '79063',
        '79240': '79185',
        '86043': '86082',
        '79051': '79179',
        '22102': '22046',
        '56038': '56061',
        '49136': '49331',
        '49148': '49367',
        '27653': '27213',
        '76301': '76618',
        '68133': '68240',
        '68031': '68006',
        '22192': '22209',
        '22167': '22107',
        '22080': '22203',
        '22066': '22046',
        
        # Batch13映射规则
        '17189': '17219',
        '67560': '67153',
        '49175': '49228',
        '49234': '49228',
        '72203': '72071',
        '14611': '14658',
        '80608': '80621',
        '27510': '27448',
        '67431': '67004',
        '05120': '05001',
        '27175': '27070',
        '22298': '22158',
        
        # 新增的INSEE查询映射
        '05043': '05039',
        '05141': '05039',
        '14294': '14554',
        '25137': '25368',
        '25250': '25558',
        '25576': '25575',
        '25593': '25147',
        '27574': '27302',
        '27581': '27263',
        '27636': '27638',
        '27639': '27638',
        '28361': '28015',
        '38312': '38407',
        '39287': '39137',
        '44160': '44003',
        '50071': '50535',
        '50114': '50115',
        '50206': '50597',
        '50406': '50535',
        '50508': '50591',
        '52509': '52405',
        '61073': '61007',
        '61173': '61153',
        '61353': '61007',
        '61465': '61007',
        '61478': '61007',
        '61489': '61007',
        '69152': '69149',
        '74274': '74289',
        '78524': '78158',
        '79072': '79013',
        
        # Batch14映射规则（特殊区域映射）
        '38000': '38185',
        '07000': '07186',
        '49149': '49261',
        '71000': '71270',
        '92000': '92050',
        '21000': '21231',
        '13000': '13055',
        '68000': '68066',
        '44000': '44109',
        '57000': '57463',
        '85000': '85191',
        '53000': '53130',
        '61000': '61001',
        '22000': '22278',
        '49000': '49007',
        '36000': '36044',
        '73000': '73065',
        '80000': '80021',
        '45000': '45234',
        '26000': '26362',
        '02000': '02408',
        '25000': '25056',
        '06000': '06088',
        '01000': '01053',
        '17000': '17300',
        '88000': '88160',
        '76000': '76540',
        '78000': '78646',
        '37000': '37261',
        '72000': '72181',
        '14000': '14118',
        '89000': '89024',
        '39000': '39300',
        '54000': '54395',
        '56000': '56260',
        '29000': '29232',
        '62000': '62041',
        '31000': '31555',
        '50000': '50502',
        '20247': '2B261',
        '60000': '60057',
        '93000': '93008',
        '94000': '94028',
        '41000': '41018',
        '83000': '83137',
        '77000': '77288',
        '63000': '63113',
        '95000': '95127',
        '74000': '74010',
        '33000': '33063',
        '87000': '87085',
        '35000': '35238',
        '67000': '67482',
        '55000': '55029',
        '91000': '91228',
        '65000': '65440',
        '97600': '97611',
        '40000': '40192',
        '64000': '64445',
        '70000': '70550',
        '59000': '59350',
        '49126': '49069',
        '49144': '44225',
        '52000': '52121',
        '66000': '66136',
        '03000': '03190',
        '38600': '38169',
        '90000': '90010',
        '78510': '78624',
        '97400': '97411',
        '28000': '28085',
        '79000': '79191',
        '51000': '51108',
        '86000': '86194',
        '08000': '08105',
        '81000': '81004',
        '20004': '2A004',
        '34000': '34172',
        '27000': '27229',
        '05000': '05061',
        '20000': '2A004',
        '24000': '24322',
        # 补充的batch14映射规则
        '36257': '35267',
        '44160': '49160',
        '44225': '44180'
    }
    
    # 应用具体映射规则
    for insee_code, codgeo_code in specific_mappings.items():
        result_df.loc[result_df['home_insee'] == insee_code, 'home_codgeo'] = codgeo_code
    
    # 应用特殊规则（与原脚本相同）
    # 75开头的INSEE编码统一设为75056（巴黎地区）
    mask_75 = result_df['home_insee'].astype(str).str.startswith('75')
    result_df.loc[mask_75, 'home_codgeo'] = '75056'
    
    # 132开头的INSEE编码统一设为13055（马赛地区）
    mask_132 = result_df['home_insee'].astype(str).str.startswith('132')
    result_df.loc[mask_132, 'home_codgeo'] = '13055'
    
    # 6938开头的INSEE编码统一设为69123（里昂地区）
    mask_6938 = result_df['home_insee'].astype(str).str.startswith('6938')
    result_df.loc[mask_6938, 'home_codgeo'] = '69123'
    
    # 99开头的INSEE编码统一设为99000（跨境地区）
    mask_99 = result_df['home_insee'].astype(str).str.startswith('99')
    result_df.loc[mask_99, 'home_codgeo'] = '99000'
    
    print(f"✓ 成功创建home_codgeo列")
    return result_df

def create_tuu_mapping_from_excel(aav_tuu_df):
    """
    从Excel文件创建TUU映射字典
    """
    if aav_tuu_df is None:
        return {}
    
    # 自动检测列名
    aav_tuu_columns = list(aav_tuu_df.columns)
    
    # 查找可能的连接字段
    possible_insee_cols = [col for col in aav_tuu_columns if any(keyword in col.lower() for keyword in ['insee', 'codgeo', 'code'])]
    possible_tuu_cols = [col for col in aav_tuu_columns if any(keyword in col.lower() for keyword in ['tuu', 'tuu2020'])]
    
    if not possible_insee_cols or not possible_tuu_cols:
        return {}
    
    insee_col = possible_insee_cols[0]
    tuu_col = possible_tuu_cols[0]
    
    # 创建映射字典
    mapping_data = aav_tuu_df[[insee_col, tuu_col]].dropna().copy()
    mapping_data[insee_col] = mapping_data[insee_col].astype(str)
    
    # 添加特殊规则
    tuu_mapping_dict = dict(zip(mapping_data[insee_col], mapping_data[tuu_col]))
    tuu_mapping_dict['75056'] = 8  # 巴黎地区特殊规则
    tuu_mapping_dict['99000'] = 9  # 跨境地区特殊规则（Transfrontalier）
    
    return tuu_mapping_dict

def create_tuu_home_column(household_df, tuu_mapping_dict):
    """
    根据映射规则创建tuu_home列
    """
    result_df = household_df.copy()
    
    # 为home_codgeo创建tuu_home
    if 'home_codgeo' in household_df.columns:
        result_df['tuu_home'] = result_df['home_codgeo'].map(tuu_mapping_dict)
    
    return result_df

def process_single_dataset(dataset_name, source_dir, output_dir, tuu_mapping_dict):
    """
    处理单个数据集的households.parquet文件
    """
    print(f"\n{'='*60}")
    print(f"🔄 处理数据集: {dataset_name}")
    print(f"{'='*60}")
    
    # 构建输入文件路径
    household_file = os.path.join(source_dir, dataset_name, 'households.parquet')
    
    # 检查文件是否存在
    if not os.path.exists(household_file):
        print(f"❌ 文件不存在: {household_file}")
        return {'status': 'failed', 'reason': 'file_not_found'}
    
    try:
        # 读取household数据
        household_df = read_parquet_safe(household_file)
        print(f"✓ 成功读取household数据，形状: {household_df.shape}")
        
        # 检查必要的列是否存在
        if 'home_insee' not in household_df.columns:
            print(f"❌ 缺少必要的列: home_insee")
            return {'status': 'failed', 'reason': 'missing_columns', 'missing_cols': ['home_insee']}
        
        # 第一步：创建home_codgeo列
        household_with_codgeo = create_home_codgeo_column(household_df)
        
        # 第二步：创建tuu_home列
        household_final = create_tuu_home_column(household_with_codgeo, tuu_mapping_dict)
        
        # 转换tuu_home列为数值类型
        if 'tuu_home' in household_final.columns:
            household_final['tuu_home'] = pd.to_numeric(household_final['tuu_home'], errors='coerce')
        
        # 构建输出文件路径
        output_filename = f"{dataset_name}.households.tuu_home.parquet"
        output_file = os.path.join(output_dir, output_filename)
        
        # 保存结果
        household_final.to_parquet(output_file, index=False)
        print(f"✓ 结果已保存: {output_file}")
        
        # 统计信息
        stats = {
            'total_records': len(household_final),
            'tuu_home_mapped': household_final['tuu_home'].notna().sum() if 'tuu_home' in household_final.columns else 0,
        }
        
        print(f"📊 统计信息:")
        print(f"  总记录数: {stats['total_records']}")
        print(f"  tuu_home映射成功: {stats['tuu_home_mapped']}")
        
        return {
            'status': 'success',
            'stats': stats,
            'output_file': output_file
        }
        
    except Exception as e:
        print(f"❌ 处理失败: {str(e)}")
        return {
            'status': 'failed',
            'reason': 'processing_error',
            'error': str(e)
        }

def main():
    print("🚀 批量为所有数据集的household.parquet添加TUU_HOME列")
    print("=" * 80)
    
    # 设置路径
    source_dir = "/Users/fengzhonghui/Desktop/NewStd"
    output_dir = "/Users/fengzhonghui/Desktop/MOBIS/1002/tuu_home_mapping_all"
    aav_file = "/Users/fengzhonghui/Desktop/MOBIS/aav_uu.xlsx"
    
    # 创建输出目录
    os.makedirs(output_dir, exist_ok=True)
    print(f"📁 输出目录: {output_dir}")
    
    # 读取TUU映射文件
    print(f"\n📖 读取TUU映射文件: {aav_file}")
    tuu_mapping_dict = {'75056': 8}  # 默认特殊规则
    
    if os.path.exists(aav_file):
        try:
            # 尝试读取Data工作表
            try:
                aav_tuu_df = read_excel_smart(aav_file, sheet_name='Data')
            except:
                # 如果Data工作表不存在，读取默认工作表
                aav_tuu_df = read_excel_smart(aav_file)
            
            tuu_mapping_dict = create_tuu_mapping_from_excel(aav_tuu_df)
            print(f"✓ 成功创建包含 {len(tuu_mapping_dict)} 个映射关系的TUU字典")
        except Exception as e:
            print(f"❌ 读取Excel文件失败: {e}")
            print("⚠️ 将仅使用特殊规则（75056 → TUU = 8）")
    else:
        print(f"❌ Excel文件不存在: {aav_file}")
        print("⚠️ 将仅使用特殊规则（75056 → TUU = 8）")
    
    # 获取所有数据集目录
    print(f"\n🔍 扫描数据集目录: {source_dir}")
    dataset_dirs = []
    
    for item in os.listdir(source_dir):
        item_path = os.path.join(source_dir, item)
        if os.path.isdir(item_path):
            # 修复变量名错误：dataset_name -> item
            # 修复文件名：household.parquet -> households.parquet
            household_file = os.path.join(source_dir, item, 'households.parquet')
            if os.path.exists(household_file):
                dataset_dirs.append(item)
    
    dataset_dirs.sort()
    print(f"✓ 发现 {len(dataset_dirs)} 个包含household.parquet的数据集")
    
    # 处理每个数据集
    results = []
    start_time = time.time()
    
    for i, dataset_name in enumerate(dataset_dirs, 1):
        print(f"\n📊 进度: {i}/{len(dataset_dirs)}")
        result = process_single_dataset(dataset_name, source_dir, output_dir, tuu_mapping_dict)
        results.append({
            'dataset': dataset_name,
            **result
        })
    
    # 生成总结报告
    end_time = time.time()
    total_time = end_time - start_time
    
    print(f"\n{'='*80}")
    print(f"🎉 批量处理完成！")
    print(f"{'='*80}")
    
    successful = [r for r in results if r['status'] == 'success']
    failed = [r for r in results if r['status'] == 'failed']
    
    print(f"⏱️ 总耗时: {total_time:.2f} 秒")
    print(f"✅ 成功处理: {len(successful)} 个数据集")
    print(f"❌ 处理失败: {len(failed)} 个数据集")
    
    if successful:
        print(f"\n✅ 成功处理的数据集:")
        for result in successful:
            stats = result.get('stats', {})
            print(f"  📁 {result['dataset']}: {stats.get('total_records', 0)} 条记录")
    
    if failed:
        print(f"\n❌ 处理失败的数据集:")
        for result in failed:
            reason = result.get('reason', 'unknown')
            print(f"  📁 {result['dataset']}: {reason}")
    
    # 保存详细报告
    report_file = os.path.join(output_dir, 'batch_household_tuu_home_report.txt')
    with open(report_file, 'w', encoding='utf-8') as f:
        f.write("批量Household TUU_HOME处理报告\n")
        f.write("=" * 50 + "\n\n")
        f.write(f"处理时间: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"总耗时: {total_time:.2f} 秒\n")
        f.write(f"总数据集: {len(dataset_dirs)}\n")
        f.write(f"成功处理: {len(successful)}\n")
        f.write(f"处理失败: {len(failed)}\n\n")
        
        f.write("详细结果:\n")
        f.write("-" * 30 + "\n")
        for result in results:
            f.write(f"数据集: {result['dataset']}\n")
            f.write(f"状态: {result['status']}\n")
            if result['status'] == 'success':
                stats = result.get('stats', {})
                f.write(f"  总记录数: {stats.get('total_records', 0)}\n")
                f.write(f"  tuu_home映射: {stats.get('tuu_home_mapped', 0)}\n")
                f.write(f"  输出文件: {result.get('output_file', '')}\n")
            else:
                f.write(f"  失败原因: {result.get('reason', 'unknown')}\n")
                if 'error' in result:
                    f.write(f"  错误信息: {result['error']}\n")
            f.write("\n")
    
    print(f"\n📋 详细报告已保存: {report_file}")
    print(f"📁 所有输出文件位于: {output_dir}")

if __name__ == "__main__":
    main()