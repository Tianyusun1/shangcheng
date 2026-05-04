from DrissionPage import ChromiumPage
import time
import random


def save_jd_html_by_url(keyword, max_pages):
    print("[INFO] 启动 DrissionPage 浏览器环境...")
    page = ChromiumPage()

    print("\n[SYSTEM] 正在打开京东登录页...")
    page.get("https://passport.jd.com/new/login.aspx")

    print("\n🚨🚨🚨 【系统提示】 🚨🚨🚨")
    print("请在弹出的浏览器中扫码登录京东。")
    print("系统正在自动监听登录状态，请耐心等待...")

    # 轮询检测是否登录成功
    while 'passport.jd.com' in page.url:
        time.sleep(1)

    print("\n✅ [SYSTEM] 检测到登录成功！网页已跳转...")
    # 【核心修改点 1】：登录成功后，给京东首页分配 5 秒钟的彻底加载和 Cookie 写入时间
    print("[INFO] 正在等待浏览器彻底写入鉴权 Cookie (5秒)...")
    time.sleep(5)

    for p in range(1, max_pages + 1):
        jd_page = 2 * p - 1
        url = f'https://search.jd.com/Search?keyword={keyword}&page={jd_page}&enc=utf-8'

        print(f"\n[INFO] ================= 正在跳转第 {p} 页 =================")
        print(f"[INFO] 目标 URL: {url}")

        page.get(url)

        # 【核心修改点 2】：强制等待 15 秒！
        # 京东的商品卡片需要等 JS 执行完才会渲染，且网络慢或遭遇反爬检测时会更久
        print("[INFO] 页面基础请求完成，强制等待 15 秒，确保动态商品卡片全部渲染完毕...")
        time.sleep(15)

        print("[INFO] 开始缓慢下拉加载全部商品数据...")
        for i in range(1, 7):
            page.scroll.to_location(0, i * 1500)
            # 下拉的间隔也稍微拉长一点，防止滑得太快图片加载不出来
            time.sleep(random.uniform(1.5, 2.5))

        page.scroll.to_bottom()
        # 到底部后再等 3 秒，逼出最后一批懒加载商品
        time.sleep(3)

        print(f"[INFO] 正在提取并保存第 {p} 页的纯 HTML 源码...")
        html_content = page.html

        file_name = f"jd_{keyword}_page_{p}.html"
        with open(file_name, "w", encoding="utf-8") as f:
            f.write(html_content)
        print(f"[SUCCESS] 第 {p} 页 HTML 保存成功: {file_name}")

        # 翻页之间的缓冲间隔，防止被识别为机器人
        time.sleep(random.uniform(3.0, 5.0))

    print("\n🎉 [SUCCESS] 所有页面抓取完毕！准备移交解析程序...")
    page.quit()