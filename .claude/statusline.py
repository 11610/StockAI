import json
import os
import glob

def main():
    snapshot = 'none'
    try:
        with open('backtest/results/daily_analysis/latest.json', 'r', encoding='utf-8') as f:
            data = json.load(f)
            snapshot = data.get('analysis_date', data.get('date', 'none'))
    except Exception:
        pass

    product_count = len([p for p in glob.glob('data/products/*') if os.path.isfile(p)])
    print(f'[StockAI] Snap:{snapshot} | Products:{product_count}')

if __name__ == '__main__':
    main()
