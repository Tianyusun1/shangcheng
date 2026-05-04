from flask import Flask, jsonify, request
from flask_cors import CORS
import pymysql
import threading
import time
import os
import csv
from pachong import save_jd_html_by_url
from jiexi import parse_jd_html

# 设置 static_url_path 让 Flask 能够直接提供图片访问服务
app = Flask(__name__, static_url_path='/static')
CORS(app)


def get_db_connection():
    return pymysql.connect(
        host='localhost', user='root', password='lichao123',  # ⚠️ 记得改成你的真实密码
        database='jd_analysis', cursorclass=pymysql.cursors.DictCursor
    )


# ================= 1. 登录注册 =================
@app.route('/api/login', methods=['POST'])
def login():
    data = request.json
    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
            cursor.execute("SELECT id, username, avatar FROM users WHERE username=%s AND password=%s",
                           (data.get('username'), data.get('password')))
            user = cursor.fetchone()
        conn.close()
        if user: return jsonify({"code": 200, "msg": "登录成功", "data": user})
        return jsonify({"code": 401, "msg": "账号或密码错误"})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@app.route('/api/register', methods=['POST'])
def register():
    data = request.json
    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
            cursor.execute("SELECT * FROM users WHERE username=%s", (data.get('username'),))
            if cursor.fetchone(): return jsonify({"code": 400, "msg": "该账号已被注册"})

            # 默认头像
            default_avatar = "https://cube.elemecdn.com/3/7c/3ea6beec64369c2642b92c6726f1epng.png"
            cursor.execute("INSERT INTO users (username, password, avatar) VALUES (%s, %s, %s)",
                           (data.get('username'), data.get('password'), default_avatar))
            conn.commit()
        conn.close()
        return jsonify({"code": 200, "msg": "注册成功，请去登录"})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


# ================= 头像管理 (本地上传 & 重置) =================
@app.route('/api/user/avatar/upload', methods=['POST'])
def upload_avatar():
    """处理本地图片上传"""
    if 'file' not in request.files:
        return jsonify({"code": 400, "msg": "没有接收到文件"})

    file = request.files['file']
    user_id = request.form.get('id')

    if file.filename == '':
        return jsonify({"code": 400, "msg": "文件名为空"})

    try:
        # 1. 确保保存目录存在 (在你的项目下自动创建 static/avatars 文件夹)
        upload_dir = os.path.join(app.root_path, 'static', 'avatars')
        os.makedirs(upload_dir, exist_ok=True)

        # 2. 构造安全的文件名 (加时间戳防止重名)
        ext = file.filename.rsplit('.', 1)[-1] if '.' in file.filename else 'png'
        new_filename = f"avatar_uid{user_id}_{int(time.time())}.{ext}"
        file_path = os.path.join(upload_dir, new_filename)

        # 3. 保存文件到本地
        file.save(file_path)

        # 4. 生成可以被前端访问的网络 URL
        avatar_url = f"http://127.0.0.1:5000/static/avatars/{new_filename}"

        # 5. 更新数据库
        conn = get_db_connection()
        with conn.cursor() as cursor:
            cursor.execute("UPDATE users SET avatar=%s WHERE id=%s", (avatar_url, user_id))
            conn.commit()
        conn.close()

        return jsonify({"code": 200, "msg": "头像上传成功！", "avatar": avatar_url})
    except Exception as e:
        return jsonify({"code": 500, "msg": "上传失败: " + str(e)})


@app.route('/api/user/avatar', methods=['POST'])
def reset_avatar():
    """处理恢复默认头像"""
    data = request.json
    user_id = data.get('id')
    avatar_url = "https://cube.elemecdn.com/0/88/03b0d39583f48206768a7534e55bcpng.png"

    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
            cursor.execute("UPDATE users SET avatar=%s WHERE id=%s", (avatar_url, user_id))
            conn.commit()
        conn.close()
        return jsonify({"code": 200, "msg": "头像已重置为默认", "avatar": avatar_url})
    except Exception as e:
        return jsonify({"code": 500, "msg": "操作失败: " + str(e)})


# ================= 2. 爬虫调度与记录 =================
@app.route('/api/spider/start', methods=['POST'])
def start_spider():
    keyword = request.json.get('keyword', '华为')
    pages = int(request.json.get('pages', 1))

    conn = get_db_connection()
    with conn.cursor() as cursor:
        cursor.execute("INSERT INTO crawl_task (keyword, pages, status) VALUES (%s, %s, %s)",
                       (keyword, pages, '抓取中...'))
        task_id = cursor.lastrowid
        conn.commit()
    conn.close()

    def real_spider():
        try:
            print(f"\n[后台系统] 🚀 真实爬虫调度启动！准备抓取【{keyword}】共 {pages} 页...")
            # 1. 启动 DrissionPage 爬取 HTML
            save_jd_html_by_url(keyword, max_pages=pages)

            # 2. 调用修改后的 jiexi.py，它会把数据丢进 data_drop/ 文件夹
            for p in range(1, pages + 1):
                html_file = f"jd_{keyword}_page_{p}.html"
                if os.path.exists(html_file):
                    parse_jd_html(html_file)

            # 3. 爬虫任务结束，更新任务状态。
            # 注意：此时数据并没有进 MySQL，而是躺在 data_drop/ 里等待 Spark 引擎消费！
            conn_bg = get_db_connection()
            with conn_bg.cursor() as cur:
                cur.execute("UPDATE crawl_task SET status='已完成' WHERE id=%s", (task_id,))
                conn_bg.commit()
            conn_bg.close()
            print(f"\n🎉 [后台系统] 【{keyword}】网页抓取与数据投递完成！Spark 引擎将自动接管后续清洗与入库...")
        except Exception as e:
            print(f"\n❌ [后台系统] 爬虫异常: {e}")
            conn_bg = get_db_connection()
            with conn_bg.cursor() as cur:
                cur.execute("UPDATE crawl_task SET status='失败' WHERE id=%s", (task_id,))
                conn_bg.commit()
            conn_bg.close()
            
    threading.Thread(target=real_spider).start()
    return jsonify({"code": 200, "msg": f"任务已提交！🚨 浏览器即将自动弹起，请扫码登录。系统将自动完成抓取！"})


@app.route('/api/spider/list', methods=['GET'])
def get_spider_list():
    conn = get_db_connection()
    with conn.cursor() as cursor:
        cursor.execute("SELECT * FROM crawl_task ORDER BY id DESC LIMIT 20")
        results = cursor.fetchall()
    conn.close()
    return jsonify({"code": 200, "data": results})


# ================= 3. 数据大屏动态接口 (8大图表) =================
# ================= 3. 数据大屏动态接口 (超级扩展版) =================
# ================= 3. 数据大屏动态接口 (终极扩容 22图表版) =================
@app.route('/api/sales/dashboard', methods=['GET'])
def get_dashboard_data():
    keyword = f"%{request.args.get('keyword', '')}%"
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            # --- 1. 核心 KPI ---
            cursor.execute(
                "SELECT COUNT(*) as sku_count, COUNT(DISTINCT shop_name) as shop_count, SUM(estimated_sales) as total_sales, SUM(estimated_revenue) as total_rev, AVG(price) as avg_price FROM jd_goods_detail WHERE keyword LIKE %s",
                (keyword,))
            kpis = cursor.fetchone()

            # --- 2. 基础排名 ---
            cursor.execute(
                "SELECT product_name, estimated_revenue as value FROM jd_goods_detail WHERE keyword LIKE %s ORDER BY estimated_revenue DESC LIMIT 10",
                (keyword,))
            top_revenue = cursor.fetchall()

            cursor.execute(
                "SELECT product_name, estimated_sales as value FROM jd_goods_detail WHERE keyword LIKE %s ORDER BY estimated_sales DESC LIMIT 10",
                (keyword,))
            top_sales = cursor.fetchall()

            cursor.execute(
                "SELECT product_name, estimated_revenue as value FROM jd_goods_detail WHERE keyword LIKE %s AND estimated_revenue > 0 ORDER BY estimated_revenue ASC LIMIT 10",
                (keyword,))
            bottom_revenue = cursor.fetchall()

            # --- 3. 店铺维度 ---
            cursor.execute(
                "SELECT shop_name as name, SUM(estimated_revenue) as value FROM jd_goods_detail WHERE keyword LIKE %s GROUP BY shop_name ORDER BY value DESC LIMIT 10",
                (keyword,))
            shop_rev_dist = cursor.fetchall()

            cursor.execute(
                "SELECT shop_name as name, SUM(estimated_sales) as value FROM jd_goods_detail WHERE keyword LIKE %s GROUP BY shop_name ORDER BY value DESC LIMIT 10",
                (keyword,))
            shop_sales_dist = cursor.fetchall()

            cursor.execute(
                "SELECT shop_name as name, COUNT(*) as value FROM jd_goods_detail WHERE keyword LIKE %s GROUP BY shop_name ORDER BY value DESC LIMIT 10",
                (keyword,))
            shop_sku_count = cursor.fetchall()

            cursor.execute(
                "SELECT shop_name as name, AVG(price) as value FROM jd_goods_detail WHERE keyword LIKE %s GROUP BY shop_name ORDER BY value DESC LIMIT 10",
                (keyword,))
            shop_avg_price = cursor.fetchall()

            # --- 4. 价格带 (修复 NULL 与 Decimal Bug 的核心) ---
            price_sql = """
                SELECT CASE 
                    WHEN price < 500 THEN '500以下' WHEN price BETWEEN 500 AND 1500 THEN '500-1500'
                    WHEN price BETWEEN 1500 AND 3000 THEN '1500-3000' ELSE '3000以上' 
                END as name, 
                IFNULL(SUM(estimated_sales), 0) as sales_val, 
                IFNULL(SUM(estimated_revenue), 0) as rev_val, 
                COUNT(*) as sku_val
                FROM jd_goods_detail WHERE keyword LIKE %s GROUP BY name
            """
            cursor.execute(price_sql, (keyword,))
            # 强制转换为 Python 原生 float/int，彻底杜绝 ECharts 渲染白屏
            price_bands = [{'name': r['name'], 'sales_val': float(r['sales_val']), 'rev_val': float(r['rev_val']),
                            'sku_val': int(r['sku_val'])} for r in cursor.fetchall()]

            # --- 5. 散点与对比 ---
            cursor.execute(
                "SELECT price, estimated_sales, product_name, estimated_revenue FROM jd_goods_detail WHERE keyword LIKE %s AND price>0 AND estimated_sales>0 LIMIT 300",
                (keyword,))
            scatter_data = cursor.fetchall()

            cursor.execute(
                "SELECT keyword as name, SUM(estimated_revenue) as rev, SUM(estimated_sales) as sales, AVG(price) as price FROM jd_goods_detail GROUP BY keyword")
            keyword_compare = cursor.fetchall()

            # --- 6. 新增：为额外 8 个高阶图表提供专供数据 ---
            # Treemap 专属：前 30 大商品矩阵
            cursor.execute(
                "SELECT product_name as name, estimated_revenue as value FROM jd_goods_detail WHERE keyword LIKE %s ORDER BY value DESC LIMIT 30",
                (keyword,))
            treemap_data = cursor.fetchall()

            # 双向条形图：店铺销量与均价横向剪刀差
            cursor.execute(
                "SELECT shop_name as name, SUM(estimated_sales) as sales, AVG(price) as price FROM jd_goods_detail WHERE keyword LIKE %s GROUP BY shop_name ORDER BY sales DESC LIMIT 8",
                (keyword,))
            shop_bi_data = cursor.fetchall()

            # 旭日图层级树结构：提取店铺下最吸金的商品
            cursor.execute(
                "SELECT shop_name as parent, product_name as name, estimated_revenue as value FROM jd_goods_detail WHERE keyword LIKE %s AND estimated_revenue>0 ORDER BY estimated_revenue DESC LIMIT 60",
                (keyword,))
            raw_sunburst = cursor.fetchall()
            sunburst_dict = {}
            for row in raw_sunburst:
                p = row['parent']
                if p not in sunburst_dict: sunburst_dict[p] = []
                sunburst_dict[p].append({"name": row['name'][:6] + '..', "value": float(row['value'])})
            sunburst_data = [{"name": k, "children": v} for k, v in list(sunburst_dict.items())[:6]]

            # 漏斗图模拟
            fs = float(kpis['total_sales'] or 0)
            funnel_data = [
                {"value": fs * 100, "name": '展现量'}, {"value": fs * 20, "name": '点击量'},
                {"value": fs * 5, "name": '加购量'}, {"value": fs, "name": '成交量'}
            ]

        return jsonify({"code": 200, "data": {
            "kpis": kpis,
            "top_revenue": top_revenue, "top_sales": top_sales, "bottom_revenue": bottom_revenue,
            "shop_rev_dist": shop_rev_dist, "shop_sales_dist": shop_sales_dist,
            "shop_sku_count": shop_sku_count, "shop_avg_price": shop_avg_price,
            "price_bands": price_bands, "scatter_data": scatter_data, "funnel_data": funnel_data,
            "keyword_compare": keyword_compare, "treemap_data": treemap_data,
            "shop_bi_data": shop_bi_data, "sunburst_data": sunburst_data
        }})
    finally:
        conn.close()

#================= 4. 数据管理 (增删改查) =================
@app.route('/api/goods/list', methods=['GET'])
def get_goods_list():
    page, limit = int(request.args.get('page', 1)), int(request.args.get('limit', 10))
    keyword = f"%{request.args.get('keyword', '')}%"
    offset = (page - 1) * limit
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) as total FROM jd_goods_detail WHERE keyword LIKE %s OR product_name LIKE %s",
                (keyword, keyword))
            total = cursor.fetchone()['total']
            cursor.execute(
                "SELECT * FROM jd_goods_detail WHERE keyword LIKE %s OR product_name LIKE %s ORDER BY id DESC LIMIT %s, %s",
                (keyword, keyword, offset, limit))
            items = cursor.fetchall()
        return jsonify({"code": 200, "data": {"items": items, "total": total}})
    finally:
        conn.close()


@app.route('/api/goods/add', methods=['POST'])
def add_goods():
    data = request.json
    rev = float(data.get('price', 0)) * int(data.get('estimated_sales', 0))
    conn = get_db_connection()
    with conn.cursor() as cursor:
        cursor.execute(
            "INSERT INTO jd_goods_detail (keyword, sku_id, product_name, shop_name, price, estimated_sales, estimated_revenue) VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (
            data.get('keyword'), data.get('sku_id'), data.get('product_name'), data.get('shop_name'), data.get('price'),
            data.get('estimated_sales'), rev))
        conn.commit()
    conn.close()
    return jsonify({"code": 200, "msg": "新增成功"})


@app.route('/api/goods/update', methods=['POST'])
def update_goods():
    data = request.json
    rev = float(data.get('price', 0)) * int(data.get('estimated_sales', 0))
    conn = get_db_connection()
    with conn.cursor() as cursor:
        cursor.execute(
            "UPDATE jd_goods_detail SET keyword=%s, sku_id=%s, product_name=%s, shop_name=%s, price=%s, estimated_sales=%s, estimated_revenue=%s WHERE id=%s",
            (
            data.get('keyword'), data.get('sku_id'), data.get('product_name'), data.get('shop_name'), data.get('price'),
            data.get('estimated_sales'), rev, data.get('id')))
        conn.commit()
    conn.close()
    return jsonify({"code": 200, "msg": "修改成功"})


@app.route('/api/goods/delete/<int:id>', methods=['POST'])
def delete_goods(id):
    conn = get_db_connection()
    with conn.cursor() as cursor:
        cursor.execute("DELETE FROM jd_goods_detail WHERE id=%s", (id,))
        conn.commit()
    conn.close()
    return jsonify({"code": 200, "msg": "删除成功"})


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)