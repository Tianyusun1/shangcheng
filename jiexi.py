from bs4 import BeautifulSoup
import os
import json


def parse_jd_html(html_file_path):
    print(f"\n[INFO] 开始解析本地文件: {html_file_path}，准备推入大数据缓冲池...")

    if not os.path.exists(html_file_path):
        print(f"[ERROR] 找不到文件: {html_file_path}，请检查路径。")
        return

    # 从文件名提取 keyword (例如：jd_华为_page_1.html 提取出 华为)
    keyword = html_file_path.split('_')[1] if '_' in html_file_path else "未知"

    with open(html_file_path, "r", encoding="utf-8") as f:
        html_content = f.read()

    soup = BeautifulSoup(html_content, 'html.parser')
    results = []

    items = soup.find_all('div', class_=lambda c: c and 'plugin_goodsCardWrapper' in c)

    for item in items:
        try:
            sku = item.get('data-sku', '未知SKU')
            title_span = item.find('span', title=True)
            name = title_span['title'] if title_span else '未知商品'

            price_container = item.find(lambda tag: tag.name == 'span' and tag.find('i', string='¥'))
            price_str = price_container.get_text(strip=True).replace('¥', '') if price_container else '0.00'
            try:
                price_num = float(price_str)
            except ValueError:
                price_num = 0.0

            shop = '未知店铺'
            shop_spans = item.find_all('span')
            for span in shop_spans:
                text = span.get_text(strip=True)
                if '旗舰店' in text or '专卖店' in text or '专营店' in text or '自营' in text or '店' in text:
                    shop = text
                    break

            # 提取原始脏数据 (例如："已售40万+")，不在这里做清洗！留给 Spark 做！
            sales_str = '0'
            for span in item.find_all('span', title=True):
                t = span['title']
                if '已售' in t or '评价' in t or '人买' in t or '万+' in t or '人种草' in t:
                    sales_str = t
                    break

            results.append({
                'keyword': keyword,
                'sku_id': sku,
                'product_name': name,
                'shop_name': shop,
                'price': price_num,
                'sales_raw_text': sales_str
            })

        except Exception as e:
            continue

    if results:
        # 确保数据缓冲目录存在
        os.makedirs("data_drop", exist_ok=True)
        # 将数据以 JSONL (JSON Lines) 格式追加写入，这是大数据最标准的流式文件格式
        stream_file = "data_drop/real_jd_stream.json"
        with open(stream_file, "a", encoding="utf-8") as f:
            for row in results:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"🎉 [SUCCESS] 提取 {len(results)} 条脏数据，已落盘至 {stream_file} 等待 Spark 引擎消费！")


if __name__ == '__main__':
    parse_jd_html('jd_华为_page_1.html')