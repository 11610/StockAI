#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Annual Report RAG Knowledge Base - P2 年报PDF RAG知识库
用途：解析上市公司年报PDF，提取关键财务数据，建立可检索的知识库

核心功能：
1. PDF解析：提取文本、表格、关键章节
2. 智能分块：按章节/段落分块，保留上下文
3. 向量化存储：TF-IDF向量化 + 余弦相似度检索
4. 关键数据提取：自动提取财务三张表核心数据
5. 检索查询：支持自然语言查询，返回相关文本块

使用方法：
  # 步骤1：导入年报PDF
  python tools/quality_analyzer/annual_report_rag.py --import "年报.pdf" --company "盐湖股份" --code "000792" --year 2025

  # 步骤2：查询知识库
  python tools/quality_analyzer/annual_report_rag.py --query "净利润是多少" --code "000792"
  python tools/quality_analyzer/annual_report_rag.py --query "套期保值交易详情" --code "000792"
  python tools/quality_analyzer/annual_report_rag.py --query "关联交易金额" --code "000792"

  # 步骤3：提取关键财务数据
  python tools/quality_analyzer/annual_report_rag.py --extract "000792" --year 2025

  # 步骤4：列出知识库
  python tools/quality_analyzer/annual_report_rag.py --list

作者：Kimi Code CLI
日期：2026-05-30
"""

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# 尝试导入PyMuPDF
try:
    import fitz
    HAS_FITZ = True
except ImportError:
    HAS_FITZ = False
    print("警告: PyMuPDF未安装，PDF解析功能不可用")
    print("安装命令: pip install PyMuPDF")

# 配置路径
KB_DIR = Path(__file__).parent / "knowledge_base"
KB_DIR.mkdir(exist_ok=True)
INDEX_FILE = KB_DIR / "index.json"
LOG_PATH = Path(__file__).parent / "rag_log.jsonl"


@dataclass
class TextChunk:
    """文本块"""
    chunk_id: str
    text: str
    page_num: int
    section: str
    chunk_type: str  # text/table/financial_data
    metadata: dict = field(default_factory=dict)


@dataclass
class FinancialData:
    """提取的财务数据"""
    indicator: str
    value: str
    unit: str
    page_num: int
    context: str
    confidence: str = "medium"


class AnnualReportRAG:
    """年报RAG知识库"""
    
    def __init__(self):
        self.vectorizer = TfidfVectorizer(
            tokenizer=self._tokenize,
            max_features=10000,
            ngram_range=(1, 2),
            min_df=1
        )
        self.index = self._load_index()
    
    def _tokenize(self, text: str) -> List[str]:
        """中文分词（简单按字和词分割）"""
        # 简单的中文分词：保留2-4字词组
        words = []
        text = re.sub(r'[^\u4e00-\u9fff\w]', ' ', text)
        tokens = text.split()
        
        for token in tokens:
            if re.match(r'^\d+\.?\d*$', token):
                words.append(token)
            else:
                # 中文字按字切分 + 2-grams
                chars = list(token)
                words.extend(chars)
                for i in range(len(chars) - 1):
                    words.append(chars[i] + chars[i+1])
        
        return words
    
    def _load_index(self) -> Dict:
        """加载索引"""
        if INDEX_FILE.exists():
            with open(INDEX_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {"reports": []}
    
    def _save_index(self):
        """保存索引"""
        with open(INDEX_FILE, 'w', encoding='utf-8') as f:
            json.dump(self.index, f, ensure_ascii=False, indent=2)
    
    def _log(self, event_type: str, data: dict):
        """记录日志"""
        with open(LOG_PATH, 'a', encoding='utf-8') as f:
            log_entry = {
                "timestamp": datetime.now().isoformat(),
                "type": event_type,
                "data": data
            }
            f.write(json.dumps(log_entry, ensure_ascii=False) + '\n')
    
    def parse_pdf(self, pdf_path: str) -> Tuple[List[TextChunk], List[FinancialData]]:
        """解析PDF文件，提取文本块和财务数据"""
        if not HAS_FITZ:
            raise RuntimeError("PyMuPDF未安装，无法解析PDF")
        
        if not os.path.exists(pdf_path):
            raise FileNotFoundError(f"PDF文件不存在: {pdf_path}")
        
        doc = fitz.open(pdf_path)
        chunks = []
        financial_data = []
        
        # 识别关键章节
        section_patterns = {
            "重要提示": r'重要提示|董事会声明',
            "公司简介": r'公司简介|公司信息',
            "财务摘要": r'主要会计数据|主要财务指标|财务摘要',
            "管理层讨论": r'管理层讨论与分析|经营情况讨论|董事会报告',
            "财务报表": r'合并资产负债表|合并利润表|合并现金流量表',
            "附注": r'财务报表附注|附注',
            "关联交易": r'关联交易|关联方',
            "套期保值": r'套期保值|衍生品|期货|公允价值变动',
            "风险因素": r'风险因素|可能面对的风险',
            "股本变动": r'股份变动|股东情况|实际控制人',
            "重大事项": r'重大事项|重大合同|重大投资',
        }
        
        current_section = "正文"
        
        for page_num in range(len(doc)):
            page = doc[page_num]
            text = page.get_text()
            
            # 检测章节标题
            for section_name, pattern in section_patterns.items():
                if re.search(pattern, text[:500]):  # 只检查页面开头
                    current_section = section_name
                    break
            
            # 按段落分块
            paragraphs = [p.strip() for p in text.split('\n\n') if p.strip()]
            
            for i, para in enumerate(paragraphs):
                if len(para) < 10:
                    continue
                
                chunk_id = f"p{page_num}_para{i}"
                chunk = TextChunk(
                    chunk_id=chunk_id,
                    text=para,
                    page_num=page_num + 1,
                    section=current_section,
                    chunk_type="text",
                    metadata={"length": len(para)}
                )
                chunks.append(chunk)
                
                # 提取财务数据
                fin_data = self._extract_financial_data(para, page_num + 1)
                financial_data.extend(fin_data)
        
        doc.close()
        return chunks, financial_data
    
    def _extract_financial_data(self, text: str, page_num: int) -> List[FinancialData]:
        """从文本中提取财务数据"""
        data = []
        
        # 财务指标模式
        patterns = [
            (r'营业收入[\s]*([\d,\.\-]+)[\s]*([亿元万%]*)', '营业收入'),
            (r'营业成本[\s]*([\d,\.\-]+)[\s]*([亿元万%]*)', '营业成本'),
            (r'归母净利润[\s]*([\d,\.\-]+)[\s]*([亿元万%]*)', '归母净利润'),
            (r'净利润[\s]*([\d,\.\-]+)[\s]*([亿元万%]*)', '净利润'),
            (r'总资产[\s]*([\d,\.\-]+)[\s]*([亿元万%]*)', '总资产'),
            (r'净资产[\s]*([\d,\.\-]+)[\s]*([亿元万%]*)', '净资产'),
            (r'每股收益[\s]*([\d,\.\-]+)[\s]*([元%]*)', 'EPS'),
            (r'每股净资产[\s]*([\d,\.\-]+)[\s]*([元%]*)', 'BPS'),
            (r'经营活动现金流[\s]*([\d,\.\-]+)[\s]*([亿元万%]*)', '经营现金流'),
            (r'投资活动现金流[\s]*([\d,\.\-]+)[\s]*([亿元万%]*)', '投资现金流'),
            (r'筹资活动现金流[\s]*([\d,\.\-]+)[\s]*([亿元万%]*)', '筹资现金流'),
            (r'毛利率[\s]*([\d,\.\-]+)[\s]*([%]*)', '毛利率'),
            (r'净利率[\s]*([\d,\.\-]+)[\s]*([%]*)', '净利率'),
            (r'ROE[\s]*([\d,\.\-]+)[\s]*([%]*)', 'ROE'),
            (r'资产负债率[\s]*([\d,\.\-]+)[\s]*([%]*)', '资产负债率'),
            (r'所得税费用[\s]*([\-\d,\.\-]+)[\s]*([亿元万%]*)', '所得税费用'),
            (r'递延所得税资产[\s]*([\d,\.\-]+)[\s]*([亿元万%]*)', '递延所得税资产'),
            (r'研发费用[\s]*([\d,\.\-]+)[\s]*([亿元万%]*)', '研发费用'),
            (r'销售费用[\s]*([\d,\.\-]+)[\s]*([亿元万%]*)', '销售费用'),
            (r'管理费用[\s]*([\d,\.\-]+)[\s]*([亿元万%]*)', '管理费用'),
            (r'财务费用[\s]*([\d,\.\-]+)[\s]*([亿元万%]*)', '财务费用'),
            (r'应收账款[\s]*([\d,\.\-]+)[\s]*([亿元万%]*)', '应收账款'),
            (r'存货[\s]*([\d,\.\-]+)[\s]*([亿元万%]*)', '存货'),
            (r'货币资金[\s]*([\d,\.\-]+)[\s]*([亿元万%]*)', '货币资金'),
            (r'短期借款[\s]*([\d,\.\-]+)[\s]*([亿元万%]*)', '短期借款'),
            (r'长期借款[\s]*([\d,\.\-]+)[\s]*([亿元万%]*)', '长期借款'),
        ]
        
        for pattern, indicator in patterns:
            matches = re.findall(pattern, text)
            for match in matches:
                if isinstance(match, tuple):
                    value, unit = match
                else:
                    value = match
                    unit = ""
                
                # 清理数值
                value = value.replace(',', '')
                if re.match(r'^-?\d+\.?\d*$', value):
                    data.append(FinancialData(
                        indicator=indicator,
                        value=value,
                        unit=unit,
                        page_num=page_num,
                        context=text[:200],
                        confidence="high" if indicator in ['营业收入', '归母净利润', '总资产', '净资产'] else "medium"
                    ))
        
        return data
    
    def import_report(self, pdf_path: str, company_name: str, stock_code: str, year: int):
        """导入年报到知识库"""
        print(f"正在解析: {pdf_path}")
        print(f"公司: {company_name} ({stock_code}), 年份: {year}")
        
        chunks, financial_data = self.parse_pdf(pdf_path)
        
        print(f"  提取文本块: {len(chunks)} 个")
        print(f"  提取财务数据: {len(financial_data)} 条")
        
        # 构建向量索引
        texts = [chunk.text for chunk in chunks]
        if len(texts) > 0:
            tfidf_matrix = self.vectorizer.fit_transform(texts)
            vectors = tfidf_matrix.toarray().tolist()
        else:
            vectors = []
        
        # 保存数据
        report_id = f"{stock_code}_{year}"
        report_dir = KB_DIR / report_id
        report_dir.mkdir(exist_ok=True)
        
        # 保存文本块
        chunks_data = []
        for i, chunk in enumerate(chunks):
            chunk_dict = asdict(chunk)
            if i < len(vectors):
                chunk_dict['vector'] = vectors[i]
            chunks_data.append(chunk_dict)
        
        with open(report_dir / "chunks.json", 'w', encoding='utf-8') as f:
            json.dump(chunks_data, f, ensure_ascii=False, indent=2)
        
        # 保存财务数据
        fin_data_list = [asdict(fd) for fd in financial_data]
        with open(report_dir / "financial_data.json", 'w', encoding='utf-8') as f:
            json.dump(fin_data_list, f, ensure_ascii=False, indent=2)
        
        # 更新索引
        report_info = {
            "id": report_id,
            "company_name": company_name,
            "stock_code": stock_code,
            "year": year,
            "pdf_path": pdf_path,
            "import_time": datetime.now().isoformat(),
            "chunk_count": len(chunks),
            "financial_data_count": len(financial_data)
        }
        
        # 移除旧的同名报告
        self.index["reports"] = [r for r in self.index["reports"] if r["id"] != report_id]
        self.index["reports"].append(report_info)
        self._save_index()
        
        self._log("report_imported", report_info)
        
        print(f"\n✅ 导入成功: {report_id}")
        print(f"   文本块: {len(chunks)}")
        print(f"   财务数据: {len(financial_data)}")
        
        return report_id
    
    def search(self, query: str, stock_code: str = "", year: int = 0, top_k: int = 5) -> List[Dict]:
        """搜索知识库"""
        results = []
        
        # 确定搜索范围
        target_reports = self.index["reports"]
        if stock_code:
            target_reports = [r for r in target_reports if r["stock_code"] == stock_code]
        if year:
            target_reports = [r for r in target_reports if r["year"] == year]
        
        if not target_reports:
            print(f"未找到匹配的报告: code={stock_code}, year={year}")
            return []
        
        # 对每个报告进行搜索
        for report in target_reports:
            report_id = report["id"]
            report_dir = KB_DIR / report_id
            
            if not (report_dir / "chunks.json").exists():
                continue
            
            with open(report_dir / "chunks.json", 'r', encoding='utf-8') as f:
                chunks = json.load(f)
            
            if not chunks:
                continue
            
            # 准备向量
            texts = [c["text"] for c in chunks]
            vectors = [c.get("vector", []) for c in chunks]
            
            # 如果有向量，使用向量相似度
            if vectors and vectors[0]:
                try:
                    query_vec = self.vectorizer.transform([query]).toarray()
                    chunk_vecs = np.array(vectors)
                    similarities = cosine_similarity(query_vec, chunk_vecs)[0]
                    
                    for i, sim in enumerate(similarities):
                        if sim > 0.1:  # 相似度阈值
                            results.append({
                                "report_id": report_id,
                                "company": report["company_name"],
                                "year": report["year"],
                                "chunk_id": chunks[i]["chunk_id"],
                                "text": chunks[i]["text"],
                                "page_num": chunks[i]["page_num"],
                                "section": chunks[i]["section"],
                                "similarity": round(float(sim), 4)
                            })
                except Exception as e:
                    print(f"向量搜索失败: {e}, 回退到关键词搜索")
                    # 回退到关键词匹配
                    results.extend(self._keyword_search(query, report, chunks))
            else:
                # 关键词匹配
                results.extend(self._keyword_search(query, report, chunks))
        
        # 排序并返回top_k
        results.sort(key=lambda x: x["similarity"], reverse=True)
        return results[:top_k]
    
    def _keyword_search(self, query: str, report: dict, chunks: List[dict]) -> List[dict]:
        """关键词搜索（回退方案）"""
        results = []
        query_words = set(self._tokenize(query))
        
        for chunk in chunks:
            chunk_words = set(self._tokenize(chunk["text"]))
            intersection = query_words & chunk_words
            
            if intersection:
                similarity = len(intersection) / len(query_words) if query_words else 0
                results.append({
                    "report_id": report["id"],
                    "company": report["company_name"],
                    "year": report["year"],
                    "chunk_id": chunk["chunk_id"],
                    "text": chunk["text"],
                    "page_num": chunk["page_num"],
                    "section": chunk["section"],
                    "similarity": round(similarity, 4)
                })
        
        return results
    
    def extract_financial_summary(self, stock_code: str, year: int) -> Dict:
        """提取财务摘要"""
        report_id = f"{stock_code}_{year}"
        report_dir = KB_DIR / report_id
        
        if not (report_dir / "financial_data.json").exists():
            return {}
        
        with open(report_dir / "financial_data.json", 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # 去重：每个指标取置信度最高的
        summary = {}
        for item in data:
            indicator = item["indicator"]
            if indicator not in summary:
                summary[indicator] = item
            else:
                # 高置信度覆盖低置信度
                confidence_rank = {"high": 3, "medium": 2, "low": 1}
                if confidence_rank.get(item["confidence"], 0) > confidence_rank.get(summary[indicator]["confidence"], 0):
                    summary[indicator] = item
        
        return summary
    
    def list_reports(self) -> List[Dict]:
        """列出所有报告"""
        return self.index.get("reports", [])


def format_search_results(results: List[Dict], query: str) -> str:
    """格式化搜索结果"""
    lines = []
    lines.append(f"# 🔍 知识库检索结果")
    lines.append(f"\n**查询**: {query}")
    lines.append(f"**结果数**: {len(results)}")
    lines.append("")
    
    for i, r in enumerate(results, 1):
        lines.append(f"## [{i}] {r['company']} ({r['year']}) — 相似度: {r['similarity']}")
        lines.append(f"**页码**: P{r['page_num']} | **章节**: {r['section']}")
        lines.append(f"\n{r['text'][:500]}")
        if len(r['text']) > 500:
            lines.append("...")
        lines.append("")
    
    return '\n'.join(lines)


def format_financial_summary(summary: Dict, stock_code: str, year: int) -> str:
    """格式化财务摘要"""
    lines = []
    lines.append(f"# 📊 财务数据摘要: {stock_code} ({year})")
    lines.append("")
    lines.append("| 指标 | 数值 | 单位 | 页码 | 置信度 |")
    lines.append("|:---|:---:|:---:|:---:|:---:|")
    
    for indicator, item in sorted(summary.items()):
        conf_emoji = {"high": "🔒", "medium": "🔓", "low": "⚠️"}.get(item["confidence"], "❓")
        lines.append(f"| {indicator} | {item['value']} | {item['unit']} | P{item['page_num']} | {conf_emoji} |")
    
    lines.append("")
    lines.append("---")
    lines.append("\n*数据自动提取自年报PDF，仅供参考，请以官方披露为准*")
    
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description='年报PDF RAG知识库')
    parser.add_argument('--import-pdf', help='导入PDF年报')
    parser.add_argument('--company', help='公司名称')
    parser.add_argument('--code', help='股票代码')
    parser.add_argument('--year', type=int, help='年报年份')
    parser.add_argument('--query', help='查询内容')
    parser.add_argument('--extract', help='提取财务摘要（股票代码）')
    parser.add_argument('--list', action='store_true', help='列出知识库中的所有报告')
    parser.add_argument('--output', '-o', help='输出文件路径')
    parser.add_argument('--top-k', type=int, default=5, help='返回结果数量')
    
    args = parser.parse_args()
    
    rag = AnnualReportRAG()
    
    if args.import_pdf:
        if not args.company or not args.code or not args.year:
            print("错误: 导入PDF需要 --company, --code, --year 参数")
            return
        
        report_id = rag.import_report(args.import_pdf, args.company, args.code, args.year)
        print(f"\n报告ID: {report_id}")
    
    elif args.query:
        results = rag.search(args.query, args.code or "", args.year or 0, args.top_k)
        
        if results:
            output = format_search_results(results, args.query)
            
            if args.output:
                with open(args.output, 'w', encoding='utf-8') as f:
                    f.write(output)
                print(f"结果已保存: {args.output}")
            else:
                print(output)
        else:
            print("未找到相关结果")
    
    elif args.extract:
        year = args.year or 2025
        summary = rag.extract_financial_summary(args.extract, year)
        
        if summary:
            output = format_financial_summary(summary, args.extract, year)
            
            if args.output:
                with open(args.output, 'w', encoding='utf-8') as f:
                    f.write(output)
                print(f"摘要已保存: {args.output}")
            else:
                print(output)
        else:
            print(f"未找到 {args.extract} ({year}) 的财务数据")
            print("请先使用 --import-pdf 导入年报")
    
    elif args.list:
        reports = rag.list_reports()
        
        if reports:
            print("# 📚 知识库中的报告\n")
            print("| 股票代码 | 公司 | 年份 | 文本块 | 财务数据 | 导入时间 |")
            print("|:---|:---|:---:|:---:|:---:|:---|")
            
            for r in reports:
                time_str = r["import_time"][:10] if r.get("import_time") else "N/A"
                print(f"| {r['stock_code']} | {r['company_name']} | {r['year']} | {r['chunk_count']} | {r['financial_data_count']} | {time_str} |")
        else:
            print("知识库为空")
            print("使用 --import-pdf 导入年报")
    
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
