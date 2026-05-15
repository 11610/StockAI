"""基本面分析模块。"""

from __future__ import annotations

from datetime import date, datetime, timedelta
import logging
from typing import Dict, List, Optional

import akshare as ak
import numpy as np
import pandas as pd


logger = logging.getLogger(__name__)


class FundamentalAnalyzer:
    """通用基本面分析器。"""

    def _safe_float(self, value, default: float = 0.0) -> float:
        if value is None:
            return default
        try:
            return float(str(value).replace(",", "").replace("%", "").strip())
        except (ValueError, TypeError):
            return default

    def _match_column(self, columns: List[str], keywords: List[str]) -> Optional[str]:
        for column in columns:
            text = str(column)
            if all(keyword in text for keyword in keywords):
                return column
        return None

    def _fetch_stock_daily(self, code: str, days: int = 420) -> pd.DataFrame:
        start_date = (date.today() - timedelta(days=days)).strftime("%Y%m%d")
        end_date = date.today().strftime("%Y%m%d")
        try:
            daily_df = ak.stock_zh_a_hist(
                symbol=code,
                period="daily",
                start_date=start_date,
                end_date=end_date,
                adjust="qfq",
            )
        except Exception:
            return pd.DataFrame(columns=["date", "close", "volume", "turnover"])

        if daily_df is None or daily_df.empty:
            return pd.DataFrame(columns=["date", "close", "volume", "turnover"])

        rename_map = {
            "日期": "date",
            "收盘": "close",
            "成交量": "volume",
            "换手率": "turnover",
        }
        normalized = daily_df.rename(columns=rename_map).copy()
        if "date" in normalized.columns:
            normalized["date"] = pd.to_datetime(normalized["date"])
        for column in ("close", "volume", "turnover"):
            if column in normalized.columns:
                normalized[column] = pd.to_numeric(normalized[column], errors="coerce")
        return normalized.dropna(subset=["close"]).reset_index(drop=True)

    def _fetch_realtime(self, code: str) -> Dict:
        try:
            spot_df = ak.stock_zh_a_spot_em()
        except Exception:
            return {}

        row = spot_df[spot_df["代码"] == code]
        if row.empty:
            return {}
        record = row.iloc[0]

        pe_column = self._match_column(list(spot_df.columns), ["市盈"]) or self._match_column(list(spot_df.columns), ["PE"])
        pb_column = self._match_column(list(spot_df.columns), ["市净"]) or self._match_column(list(spot_df.columns), ["PB"])
        market_cap_column = self._match_column(list(spot_df.columns), ["总市值"])
        price_column = self._match_column(list(spot_df.columns), ["最新价"]) or self._match_column(list(spot_df.columns), ["现价"])
        pct_column = self._match_column(list(spot_df.columns), ["涨跌幅"])

        return {
            "name": record.get("名称", code),
            "price": self._safe_float(record.get(price_column), None) if price_column else None,
            "change_percent": self._safe_float(record.get(pct_column), None) if pct_column else None,
            "pe": self._safe_float(record.get(pe_column), None) if pe_column else None,
            "pb": self._safe_float(record.get(pb_column), None) if pb_column else None,
            "market_cap": self._safe_float(record.get(market_cap_column), None) if market_cap_column else None,
        }

    def _fetch_financial_indicator_frame(self, code: str) -> pd.DataFrame:
        try:
            df = ak.stock_financial_analysis_indicator(symbol=code)
        except Exception:
            return pd.DataFrame()
        if df is None or df.empty:
            return pd.DataFrame()
        return df.copy()

    def _fetch_yearly_sheet(self, loader_name: str, code: str) -> pd.DataFrame:
        try:
            loader = getattr(ak, loader_name)
            df = loader(symbol=code)
        except Exception:
            return pd.DataFrame()
        if df is None or df.empty:
            return pd.DataFrame()
        return df.copy()

    def _fetch_industry_pe(self, code: str) -> Optional[float]:
        """尝试从 akshare 获取个股所属申万行业的 PE 中位数。"""
        try:
            info_df = ak.stock_individual_info_em(symbol=code)
            if info_df is None or info_df.empty:
                return None
            # 提取行业名称（兼容不同列名）
            industry_name = None
            if "item" in info_df.columns and "value" in info_df.columns:
                for keyword in ("所属行业", "行业", "industry"):
                    row = info_df[info_df["item"].astype(str).str.contains(keyword, na=False)]
                    if not row.empty:
                        industry_name = str(row.iloc[0].get("value", "")).strip()
                        break
            else:
                # 部分版本返回列为行业/代码/名称等
                col = self._match_column(list(info_df.columns), ["行业"])
                if col:
                    industry_name = str(info_df.iloc[0].get(col, "")).strip()
            if not industry_name:
                return None

            # 优先使用 stock_industry_pe_ratio
            try:
                pe_df = ak.stock_industry_pe_ratio(symbol=code)
                if pe_df is not None and not pe_df.empty:
                    name_col = self._match_column(list(pe_df.columns), ["行业", "名称"])
                    pe_col = self._match_column(list(pe_df.columns), ["市盈", "PE"])
                    if name_col and pe_col:
                        matched = pe_df[pe_df[name_col].astype(str).str.contains(industry_name, na=False)]
                        if not matched.empty:
                            return self._safe_float(matched.iloc[0].get(pe_col), None)
            except Exception:
                pass

            # 备选：通过行业板块列表获取
            try:
                board_df = ak.stock_board_industry_name_em()
                if board_df is not None and not board_df.empty:
                    name_col = self._match_column(list(board_df.columns), ["名称", "行业"])
                    pe_col = self._match_column(list(board_df.columns), ["市盈", "PE", "平均市盈"])
                    if name_col and pe_col:
                        matched = board_df[board_df[name_col].astype(str).str.contains(industry_name, na=False)]
                        if not matched.empty:
                            return self._safe_float(matched.iloc[0].get(pe_col), None)
            except Exception:
                pass
        except Exception:
            pass
        return None

    def _extract_metric_series(self, df: pd.DataFrame, keywords: List[str]) -> List[float]:
        if df is None or df.empty:
            return []
        metric_col = self._match_column(list(df.columns), keywords)
        if metric_col is None:
            return []
        series = pd.to_numeric(df[metric_col], errors="coerce").dropna()
        return [float(value) for value in series.tolist()]

    def analyze_stock(self, code: str, name: Optional[str] = None, stock_type: str = "unknown", industry_avg_pe: Optional[float] = None) -> Dict:
        daily_df = self._fetch_stock_daily(code)
        financial = self._fetch_financial_indicator_frame(code)
        realtime = self._fetch_realtime(code)

        valuation = self._analyze_valuation(code, daily_df, financial, realtime, industry_avg_pe)
        technical = self._analyze_technical(daily_df)
        quality = self._analyze_quality(financial)
        story = self.load_financial_story_context(code)

        return {
            "code": code,
            "name": name or realtime.get("name") or code,
            "type": stock_type,
            "realtime": realtime,
            "daily_df": daily_df,
            "valuation": valuation,
            "technical": technical,
            "quality": quality,
            "story": story,
            "overall_score": self._calculate_overall_score(valuation, technical, quality),
            "updated_at": datetime.now().isoformat(),
        }
    
    def _analyze_valuation(
        self,
        code: str,
        daily_df: pd.DataFrame,
        financial: Optional[pd.DataFrame],
        realtime: Optional[Dict],
        industry_avg_pe: Optional[float] = None
    ) -> Dict:
        """估值分析"""
        result = {
            'pe': None,
            'pb': None,
            'pe_percentile': None,
            'pb_percentile': None,
            'valuation_level': 'unknown',
            'score': 50
        }
        
        # 获取当前估值
        pe_raw = None
        pb_raw = None
        
        if realtime:
            pe_raw = realtime.get('pe')
            pb_raw = realtime.get('pb')
        elif financial is not None and not financial.empty:
            latest = financial.iloc[0]
            pe_column = self._match_column(list(financial.columns), ['市盈']) or self._match_column(list(financial.columns), ['PE'])
            pb_column = self._match_column(list(financial.columns), ['市净']) or self._match_column(list(financial.columns), ['PB'])
            pe_raw = latest.get(pe_column) if pe_column else None
            pb_raw = latest.get(pb_column) if pb_column else None
        
        # 安全转换为浮点数
        pe = self._safe_float(pe_raw)
        pb = self._safe_float(pb_raw)
        
        result['pe'] = pe if pe > 0 else None
        result['pb'] = pb if pb > 0 else None
        
        # 计算历史分位数
        if pe > 0:
            # 动态获取行业平均PE，失败则使用兜底值
            if industry_avg_pe is None:
                industry_avg_pe = self._fetch_industry_pe(code)
            if industry_avg_pe is None or industry_avg_pe <= 0:
                industry_avg_pe = 20
                logger.info(f"股票 {code} 无法获取行业PE，使用兜底值 20")
            pe_ratio = pe / industry_avg_pe
            
            if pe_ratio < 0.5:
                result['pe_percentile'] = 10
                result['valuation_level'] = 'very_low'
            elif pe_ratio < 0.8:
                result['pe_percentile'] = 30
                result['valuation_level'] = 'low'
            elif pe_ratio < 1.2:
                result['pe_percentile'] = 50
                result['valuation_level'] = 'medium'
            elif pe_ratio < 1.5:
                result['pe_percentile'] = 70
                result['valuation_level'] = 'high'
            else:
                result['pe_percentile'] = 90
                result['valuation_level'] = 'very_high'
        
        # 计算估值得分 (低估值高分)
        if result['pe_percentile']:
            result['score'] = 100 - result['pe_percentile']
        
        return result
    
    def _analyze_technical(self, daily_df: pd.DataFrame) -> Dict:
        """技术分析"""
        result = {
            'trend': 'unknown',
            'ma_status': 'unknown',
            'macd_signal': 'unknown',
            'volume_trend': 'unknown',
            'score': 50
        }
        
        if daily_df.empty or len(daily_df) < 20:
            return result
        
        try:
            close = daily_df['close'].values
            volume = daily_df['volume'].values
            
            current_price = close[-1]
            
            # 计算均线
            ma5 = np.mean(close[-5:])
            ma10 = np.mean(close[-10:])
            ma20 = np.mean(close[-20:])
            ma60 = np.mean(close[-60:]) if len(close) >= 60 else ma20
            
            # 判断趋势
            if current_price > ma5 > ma10 > ma20:
                result['trend'] = 'strong_up'
                result['ma_status'] = 'bullish'
                trend_score = 80
            elif current_price > ma20:
                result['trend'] = 'up'
                result['ma_status'] = 'bullish'
                trend_score = 65
            elif current_price < ma5 < ma10 < ma20:
                result['trend'] = 'strong_down'
                result['ma_status'] = 'bearish'
                trend_score = 20
            elif current_price < ma20:
                result['trend'] = 'down'
                result['ma_status'] = 'bearish'
                trend_score = 35
            else:
                result['trend'] = 'sideways'
                result['ma_status'] = 'neutral'
                trend_score = 50
            
            # MACD分析
            if len(close) >= 26:
                ema12 = self._ema(close, 12)
                ema26 = self._ema(close, 26)
                macd = ema12 - ema26
                signal = self._ema(macd, 9)
                
                if macd[-1] > signal[-1] and macd[-2] <= signal[-2]:
                    result['macd_signal'] = 'golden_cross'
                    trend_score += 10
                elif macd[-1] < signal[-1] and macd[-2] >= signal[-2]:
                    result['macd_signal'] = 'death_cross'
                    trend_score -= 10
                elif macd[-1] > signal[-1]:
                    result['macd_signal'] = 'bullish'
                else:
                    result['macd_signal'] = 'bearish'
            
            # 成交量趋势
            recent_vol_avg = np.mean(volume[-5:])
            prev_vol_avg = np.mean(volume[-20:-5]) if len(volume) >= 20 else recent_vol_avg
            
            vol_ratio = recent_vol_avg / prev_vol_avg if prev_vol_avg > 0 else 1
            
            if vol_ratio > 1.5:
                result['volume_trend'] = 'surge'
            elif vol_ratio > 1.1:
                result['volume_trend'] = 'increase'
            elif vol_ratio < 0.7:
                result['volume_trend'] = 'shrink'
            else:
                result['volume_trend'] = 'stable'
            
            result['score'] = max(0, min(100, trend_score))
            result['ma5'] = round(ma5, 2)
            result['ma10'] = round(ma10, 2)
            result['ma20'] = round(ma20, 2)
            result['ma60'] = round(ma60, 2)
            result['current_price'] = round(current_price, 2)
            
        except Exception as e:
            logger.error(f"技术分析失败: {e}")
        
        return result
    
    def _ema(self, data: np.ndarray, period: int) -> np.ndarray:
        """计算指数移动平均"""
        alpha = 2 / (period + 1)
        ema = np.zeros_like(data, dtype=float)
        ema[0] = data[0]
        for i in range(1, len(data)):
            ema[i] = alpha * data[i] + (1 - alpha) * ema[i-1]
        return ema
    
    def _analyze_quality(self, financial: Optional[pd.DataFrame]) -> Dict:
        """财务质量分析"""
        result = {
            'roe': None,
            'gross_margin': None,
            'net_margin': None,
            'debt_ratio': None,
            'quality_level': 'unknown',
            'score': 50
        }
        
        if financial is None or financial.empty:
            return result

        latest = financial.iloc[0]
        result['roe'] = self._safe_float(latest.get(self._match_column(list(financial.columns), ['净资产收益率']) or ''), None)
        result['gross_margin'] = self._safe_float(latest.get(self._match_column(list(financial.columns), ['销售毛利率']) or ''), None)
        result['net_margin'] = self._safe_float(latest.get(self._match_column(list(financial.columns), ['销售净利率']) or ''), None)
        result['debt_ratio'] = self._safe_float(latest.get(self._match_column(list(financial.columns), ['资产负债率']) or ''), None)
        
        # 计算质量得分
        score = 50
        
        roe = result['roe'] or 0
        if roe > 20:
            score += 15
        elif roe > 10:
            score += 10
        elif roe > 5:
            score += 5
        elif roe < 0:
            score -= 10
        
        gross_margin = result['gross_margin'] or 0
        if gross_margin > 40:
            score += 10
        elif gross_margin > 25:
            score += 5
        
        debt_ratio = result['debt_ratio'] or 50
        if debt_ratio < 40:
            score += 10
        elif debt_ratio > 70:
            score -= 10
        
        result['score'] = max(0, min(100, score))
        
        # 确定质量等级
        if result['score'] >= 75:
            result['quality_level'] = 'excellent'
        elif result['score'] >= 60:
            result['quality_level'] = 'good'
        elif result['score'] >= 40:
            result['quality_level'] = 'medium'
        else:
            result['quality_level'] = 'poor'
        
        return result
    
    def _calculate_overall_score(
        self, 
        valuation: Dict, 
        technical: Dict, 
        quality: Dict
    ) -> Dict:
        """计算综合得分"""
        # 权重分配
        weights = {
            'valuation': 0.4,
            'technical': 0.35,
            'quality': 0.25
        }
        
        total_score = (
            valuation.get('score', 50) * weights['valuation'] +
            technical.get('score', 50) * weights['technical'] +
            quality.get('score', 50) * weights['quality']
        )
        
        # 确定评级
        if total_score >= 75:
            rating = 'A'
            recommendation = '强烈推荐'
        elif total_score >= 60:
            rating = 'B'
            recommendation = '推荐'
        elif total_score >= 45:
            rating = 'C'
            recommendation = '中性'
        elif total_score >= 30:
            rating = 'D'
            recommendation = '谨慎'
        else:
            rating = 'E'
            recommendation = '回避'
        
        return {
            'total_score': round(total_score, 1),
            'rating': rating,
            'recommendation': recommendation,
            'breakdown': {
                'valuation_score': valuation.get('score', 50),
                'technical_score': technical.get('score', 50),
                'quality_score': quality.get('score', 50),
            }
        }
    
    def load_financial_story_context(self, code: str) -> Dict:
        profit_df = self._fetch_yearly_sheet("stock_profit_sheet_by_yearly_em", code)
        cashflow_df = self._fetch_yearly_sheet("stock_cash_flow_sheet_by_yearly_em", code)
        story = {
            "revenue_trend": self._extract_metric_series(profit_df, ["营业总收入"])[-3:],
            "net_profit_trend": self._extract_metric_series(profit_df, ["净利润"])[-3:],
            "operating_cashflow_trend": self._extract_metric_series(cashflow_df, ["经营活动", "现金流量净额"])[-3:],
        }
        story["cashflow_ratio"] = None
        if story["net_profit_trend"] and story["operating_cashflow_trend"]:
            latest_profit = story["net_profit_trend"][-1]
            latest_cashflow = story["operating_cashflow_trend"][-1]
            if latest_profit != 0:
                story["cashflow_ratio"] = round(latest_cashflow / latest_profit, 2)
        return story

    def estimate_profit_market_cap(self, code: str, cycle_phase: str = "观察") -> Dict:
        analysis = self.analyze_stock(code)
        story = analysis["story"]
        profits = [value for value in story.get("net_profit_trend", []) if value is not None]
        current_profit = profits[-1] if profits else None

        if current_profit is None or current_profit == 0:
            return {
                "current_market_cap": analysis.get("realtime", {}).get("market_cap"),
                "profit_1y": None,
                "profit_3y": None,
                "profit_5y": None,
                "market_cap_1y": None,
                "market_cap_3y": None,
                "market_cap_5y": None,
                "valuation_logic": "缺少稳定利润序列，无法估算长期市值区间",
            }

        base_growth = 0.12
        if len(profits) >= 2 and profits[0] > 0 and profits[-1] > 0:
            years = max(len(profits) - 1, 1)
            base_growth = (profits[-1] / profits[0]) ** (1 / years) - 1
        base_growth = max(-0.15, min(0.35, base_growth))

        phase_adjustment = {
            "复苏早期": 0.05,
            "扩张中段": 0.02,
            "筑底观察": -0.02,
            "观察": 0.0,
            "过热末段": -0.05,
        }
        growth_1y = max(-0.2, min(0.4, base_growth + phase_adjustment.get(cycle_phase, 0.0)))
        growth_3y = growth_1y * 0.75
        growth_5y = growth_3y * 0.7

        profit_1y = round(current_profit * (1 + growth_1y), 2)
        profit_3y = round(profit_1y * (1 + growth_3y) ** 2, 2)
        profit_5y = round(profit_3y * (1 + growth_5y) ** 2, 2)

        quality_score = analysis["quality"].get("score", 50)
        if quality_score >= 75:
            pe_low, pe_high = 18, 26
        elif quality_score >= 60:
            pe_low, pe_high = 14, 22
        else:
            pe_low, pe_high = 10, 16

        return {
            "current_market_cap": analysis.get("realtime", {}).get("market_cap"),
            "profit_1y": profit_1y,
            "profit_3y": profit_3y,
            "profit_5y": profit_5y,
            "market_cap_1y": [round(profit_1y * pe_low, 2), round(profit_1y * pe_high, 2)],
            "market_cap_3y": [round(profit_3y * pe_low, 2), round(profit_3y * pe_high, 2)],
            "market_cap_5y": [round(profit_5y * pe_low, 2), round(profit_5y * pe_high, 2)],
            "valuation_logic": f"按质量分数 {quality_score:.0f} 使用 {pe_low}~{pe_high} 倍 PE 估算",
        }

    def compare_stocks(self, codes: Optional[List[str]] = None) -> pd.DataFrame:
        """
        对比多只股票
        
        Args:
            codes: 股票代码列表
            
        Returns:
            pd.DataFrame: 对比结果
        """
        if not codes:
            return pd.DataFrame()
        
        results = []
        for code in codes:
            analysis = self.analyze_stock(code)
            results.append({
                'code': code,
                'name': analysis['name'],
                'type': analysis['type'],
                'price': analysis.get('realtime', {}).get('price'),
                'change_percent': analysis.get('realtime', {}).get('change_percent'),
                'pe': analysis['valuation'].get('pe'),
                'pb': analysis['valuation'].get('pb'),
                'roe': analysis['quality'].get('roe'),
                'trend': analysis['technical'].get('trend'),
                'total_score': analysis['overall_score']['total_score'],
                'rating': analysis['overall_score']['rating'],
            })
        
        df = pd.DataFrame(results)
        return df.sort_values('total_score', ascending=False)
    
    def get_top_picks(self, codes: Optional[List[str]] = None, top_n: int = 3) -> List[Dict]:
        """
        获取评分最高的股票
        
        Args:
            top_n: 返回数量
            
        Returns:
            List[Dict]: 推荐股票列表
        """
        comparison = self.compare_stocks(codes=codes)
        
        if comparison.empty:
            return []
        
        top_stocks = comparison.head(top_n)
        
        return top_stocks.to_dict('records')


# 全局基本面分析器实例
fundamental_analyzer = FundamentalAnalyzer()

