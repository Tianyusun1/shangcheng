-- ==========================================================
-- 基于动态实时计算的京东商品销售分析系统 - 数据库初始化脚本
-- ==========================================================
CREATE DATABASE IF NOT EXISTS jd_analysis DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE jd_analysis;
SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

-- 1. 用户表 (去掉复杂的权限，保留基础注册登录)
DROP TABLE IF EXISTS `users`;
CREATE TABLE `users` (
  `id` int(11) NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `username` varchar(50) NOT NULL UNIQUE COMMENT '账号',
  `password` varchar(50) NOT NULL COMMENT '密码',
  `avatar` varchar(255) DEFAULT 'https://cube.elemecdn.com/3/7c/3ea6beec64369c2642b92c6726f1epng.png',
  `create_time` timestamp DEFAULT CURRENT_TIMESTAMP
);
INSERT INTO `users` (`username`, `password`) VALUES ('admin', '123456');

-- 2. 爬虫任务记录表
DROP TABLE IF EXISTS `crawl_task`;
CREATE TABLE `crawl_task` (
    `id` int(11) NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `keyword` varchar(50) NOT NULL COMMENT '抓取关键词',
    `pages` int(11) NOT NULL COMMENT '抓取页数',
    `status` varchar(20) DEFAULT '抓取中' COMMENT '状态',
    `create_time` timestamp DEFAULT CURRENT_TIMESTAMP COMMENT '任务创建时间'
);
INSERT INTO `crawl_task` (`keyword`, `pages`, `status`) VALUES ('华为', 5, '已完成');

-- 3. 商品数据明细表 (增加 keyword 字段，支持增删改查)
DROP TABLE IF EXISTS `jd_goods_detail`;
CREATE TABLE `jd_goods_detail` (
  `id` int(11) NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `keyword` varchar(50) NOT NULL COMMENT '搜索关键词',
  `sku_id` varchar(50) NOT NULL COMMENT 'SKU',
  `product_name` varchar(255) NOT NULL COMMENT '商品名称',
  `shop_name` varchar(100) DEFAULT '未知店铺',
  `price` double(10,2) DEFAULT '0.00',
  `estimated_sales` int(11) DEFAULT '0' COMMENT '预估销量',
  `estimated_revenue` double(15,2) DEFAULT '0.00' COMMENT '总销售额'
);

-- 插入双关键词测试数据
INSERT INTO `jd_goods_detail` (`keyword`, `sku_id`, `product_name`, `shop_name`, `price`, `estimated_sales`, `estimated_revenue`) VALUES
('华为', '100331677354', '华为畅享 90 Pro Max 256GB', '华为京东自营旗舰店', 1699.15, 1000000, 1699150000.00),
('华为', '100214664142', '华为WATCH FIT 4', '华为京东自营旗舰店', 551.65, 500000, 275825000.00),
('华为', '100067834684', 'HUAWEI M-Pencil (第三代)', '华为京东自营旗舰店', 369.00, 900000, 332100000.00),
('华为', '10199349489193', '华为手机智选70pro', '佳品手机专营店', 1614.05, 9000, 14526450.00),
('华为', '100249705193', '华为 MatePad Pro 12.2英寸', '平板电脑京东自营专区', 2634.15, 4000, 10536600.00),
('小米', '100012345678', '小米 14 Pro 骁龙8Gen3', '小米京东自营旗舰店', 4999.00, 800000, 3999200000.00),
('小米', '100087654321', 'Redmi Note 13 5G', '小米京东自营旗舰店', 1199.00, 1500000, 1798500000.00),
('小米', '100099988877', '小米手环 8 Pro', '小米智能设备专营店', 399.00, 1200000, 478800000.00);

SET FOREIGN_KEY_CHECKS = 1;