import os
import sys
from pyspark.sql import SparkSession
from pyspark.sql.functions import col, when, regexp_extract, expr
from pyspark.sql.types import StructType, StructField, StringType, DoubleType

# ================= 新增这两行，一劳永逸解决报错 =================
# 强制让 Spark 启动前先检查并创建 data_drop 文件夹
os.makedirs("data_drop", exist_ok=True)
# ===============================================================

os.environ['PYSPARK_PYTHON'] = sys.executable
os.environ['PYSPARK_DRIVER_PYTHON'] = sys.executable
# ⚠️ 确保这里的 hadoop 路径是你电脑上真实的路径
os.environ['HADOOP_HOME'] = r'E:\hadoop'
os.environ['PATH'] = r'E:\hadoop\bin;' + os.environ.get('PATH', '')

# 1. 启动自带 Hive 的 Spark 引擎
spark = SparkSession.builder \
    .appName("JD_Real_Data_Hive_Pipeline") \
    .config("spark.jars.packages", "mysql:mysql-connector-java:8.0.33") \
    .config("spark.sql.warehouse.dir", "file:///E:/jd_hive_warehouse") \
    .enableHiveSupport() \
    .getOrCreate()

spark.sparkContext.setLogLevel("WARN")
spark.sql("CREATE DATABASE IF NOT EXISTS jd_dw")

# 2. 定义真实爬虫流数据的 Schema
schema = StructType([
    StructField("keyword", StringType(), True),
    StructField("sku_id", StringType(), True),
    StructField("product_name", StringType(), True),
    StructField("shop_name", StringType(), True),
    StructField("price", DoubleType(), True),
    StructField("sales_raw_text", StringType(), True)
])

print("👀 [大数据引擎] 正在监控 data_drop/ 目录下的爬虫数据流...")

# 3. 核心：让 Spark 监控 data_drop/ 文件夹 (流式读取)
json_stream = spark.readStream \
    .schema(schema) \
    .json("data_drop/")

# 4. 分布式清洗：利用 Spark SQL 内置函数，把 "40万+" 洗成 400000
cleaned_df = json_stream.withColumn(
    "num_val", regexp_extract(col("sales_raw_text"), r"(\d+(?:\.\d+)?)", 1).cast("double")
).withColumn(
    "estimated_sales",
    when(col("sales_raw_text").contains("万"), col("num_val") * 10000)
    .otherwise(col("num_val")).cast("int")
).withColumn(
    "estimated_revenue", expr("round(price * estimated_sales, 2)")
).select("keyword", "sku_id", "product_name", "shop_name", "price", "estimated_sales", "estimated_revenue")


# 5. Lambda 架构双写机制：Hive ODS 层 + MySQL ADS 层
def process_real_data(batch_df, batch_id):
    batch_df.persist()
    if batch_df.count() > 0:
        print(f"\n📦 [Spark 计算] 捕获真实爬虫数据批次 {batch_id}，清洗完毕，准备双写...")

        # 【写入 Hive】：作为历史底表保留，完美契合你的论文
        batch_df.write \
            .mode("append") \
            .saveAsTable("jd_dw.ods_real_jd_data")
        print("  -> 🐝 成功写入 Hive 离线数仓 (jd_dw.ods_real_jd_data)")

        # 【同步 MySQL】：对接你原有的 Flask + Vue 大屏
        batch_df.write \
            .format("jdbc") \
            .option("url", "jdbc:mysql://127.0.0.1:3306/jd_analysis?useSSL=false&characterEncoding=utf8") \
            .option("driver", "com.mysql.cj.jdbc.Driver") \
            .option("dbtable", "jd_goods_detail") \
            .option("user", "root") \
            .option("password", "lichao123") \
            .mode("append") \
            .save()
        print("  -> 🐬 成功同步至 MySQL 实时数据库 (jd_analysis.jd_goods_detail)")

    batch_df.unpersist()


# 6. 启动流引擎
query = cleaned_df.writeStream \
    .foreachBatch(process_real_data) \
    .outputMode("append") \
    .start()

query.awaitTermination()