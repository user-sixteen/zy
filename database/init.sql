-- ============================================================
-- 企业知识库问答系统 MySQL 初始化脚本
-- 数据库：db_enterprise_qa    字符集：utf8mb4
-- 测试账号密码均为 123456，数据库保存其 MD5 摘要（32 位小写）。
-- 注意：MD5 仅按教学要求使用，真实生产系统应改用 bcrypt 或 Argon2。
-- ============================================================

CREATE DATABASE IF NOT EXISTS db_enterprise_qa
  DEFAULT CHARACTER SET utf8mb4
  DEFAULT COLLATE utf8mb4_unicode_ci;

USE db_enterprise_qa;
SET NAMES utf8mb4;

-- 创建本地开发用业务账号，使脚本在已有 MySQL 实例上也能独立完成初始化。
-- Docker 首次启动时官方镜像可能已按环境变量创建同名账号，IF NOT EXISTS 会安全跳过。
CREATE USER IF NOT EXISTS 'qa_app'@'%' IDENTIFIED BY 'qa_password';
GRANT SELECT, INSERT, UPDATE, DELETE ON db_enterprise_qa.* TO 'qa_app'@'%';

-- 1. 用户表：role = admin 为管理员，role = user 为普通用户。
CREATE TABLE IF NOT EXISTS users (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '用户编号',
  username VARCHAR(50) NOT NULL COMMENT '登录名',
  password_hash CHAR(32) NOT NULL COMMENT '密码 MD5 摘要',
  display_name VARCHAR(50) NOT NULL COMMENT '显示名称',
  role VARCHAR(20) NOT NULL DEFAULT 'user' COMMENT '角色：admin / user',
  is_active TINYINT(1) NOT NULL DEFAULT 1 COMMENT '是否启用：1 是，0 否',
  last_login_at DATETIME NULL COMMENT '最近登录时间（UTC）',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间（UTC）',
  PRIMARY KEY (id),
  UNIQUE KEY uk_users_username (username),
  KEY idx_users_role (role)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='系统用户表';

-- 2. 知识库表：每个知识库对应一个独立的 Chroma collection，命名规则为 kb_{id}。
CREATE TABLE IF NOT EXISTS knowledge_bases (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '知识库编号',
  name VARCHAR(80) NOT NULL COMMENT '知识库名称',
  description VARCHAR(255) NOT NULL DEFAULT '' COMMENT '知识库说明',
  collection_name VARCHAR(100) NOT NULL COMMENT 'Chroma collection 名称',
  created_by INT UNSIGNED NOT NULL COMMENT '创建管理员编号',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间（UTC）',
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间（UTC）',
  PRIMARY KEY (id),
  UNIQUE KEY uk_knowledge_bases_name (name),
  UNIQUE KEY uk_knowledge_bases_collection (collection_name),
  KEY idx_knowledge_bases_created_by (created_by),
  CONSTRAINT fk_knowledge_bases_creator FOREIGN KEY (created_by) REFERENCES users (id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='知识库表';

-- 3. 知识文档表：每篇文档归属一个知识库，原文在磁盘，片段向量写入该库独立 collection。
CREATE TABLE IF NOT EXISTS documents (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '文档编号',
  knowledge_base_id INT UNSIGNED NOT NULL DEFAULT 1 COMMENT '所属知识库编号',
  title VARCHAR(120) NOT NULL COMMENT '文档标题',
  original_name VARCHAR(255) NOT NULL COMMENT '上传时的原始文件名',
  stored_name VARCHAR(255) NOT NULL COMMENT '服务器随机存储文件名',
  file_ext VARCHAR(16) NOT NULL COMMENT '文件扩展名',
  file_size INT UNSIGNED NOT NULL DEFAULT 0 COMMENT '文件字节数',
  category VARCHAR(50) NOT NULL DEFAULT '未分类' COMMENT '知识分类',
  status VARCHAR(20) NOT NULL DEFAULT 'processing' COMMENT 'processing / ready / failed',
  chunk_count INT UNSIGNED NOT NULL DEFAULT 0 COMMENT '向量片段数量',
  error_message VARCHAR(500) NULL COMMENT '向量化失败原因',
  uploaded_by INT UNSIGNED NOT NULL COMMENT '上传管理员编号',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '上传时间（UTC）',
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间（UTC）',
  PRIMARY KEY (id),
  UNIQUE KEY uk_documents_stored_name (stored_name),
  KEY idx_documents_title (title),
  KEY idx_documents_knowledge_base_id (knowledge_base_id),
  KEY idx_documents_category (category),
  KEY idx_documents_status (status),
  KEY idx_documents_created_at (created_at),
  CONSTRAINT fk_documents_uploader FOREIGN KEY (uploaded_by) REFERENCES users (id) ON DELETE RESTRICT,
  CONSTRAINT fk_documents_knowledge_base FOREIGN KEY (knowledge_base_id) REFERENCES knowledge_bases (id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='知识文档元数据表';

-- 4. 会话表：每个用户只可查看自己的历史会话，会话记录提问时选用的知识库。
CREATE TABLE IF NOT EXISTS conversations (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '会话编号',
  user_id INT UNSIGNED NOT NULL COMMENT '所属用户编号',
  knowledge_base_id INT UNSIGNED NOT NULL DEFAULT 1 COMMENT '本轮会话使用的知识库编号',
  title VARCHAR(120) NOT NULL DEFAULT '新对话' COMMENT '会话标题',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间（UTC）',
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '最近活动时间（UTC）',
  PRIMARY KEY (id),
  KEY idx_conversations_user_id (user_id),
  KEY idx_conversations_knowledge_base_id (knowledge_base_id),
  KEY idx_conversations_updated_at (updated_at),
  CONSTRAINT fk_conversations_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
  CONSTRAINT fk_conversations_knowledge_base FOREIGN KEY (knowledge_base_id) REFERENCES knowledge_bases (id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='问答会话表';

-- 5. 消息表：sources 以 JSON 保存回答引用的 Chroma 片段摘要。
CREATE TABLE IF NOT EXISTS messages (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '消息编号',
  conversation_id INT UNSIGNED NOT NULL COMMENT '所属会话编号',
  role VARCHAR(20) NOT NULL COMMENT '消息角色：user / assistant',
  content MEDIUMTEXT NOT NULL COMMENT '消息正文',
  sources JSON NULL COMMENT '助手回答的引用来源列表',
  latency_ms INT UNSIGNED NULL COMMENT '助手回答耗时（毫秒）',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '发送时间（UTC）',
  PRIMARY KEY (id),
  KEY idx_messages_conversation_id (conversation_id),
  KEY idx_messages_role (role),
  KEY idx_messages_created_at (created_at),
  CONSTRAINT fk_messages_conversation FOREIGN KEY (conversation_id) REFERENCES conversations (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='问答消息表';

-- ============================================================
-- 测试数据：3 个账号，登录密码均为 123456
-- MD5('123456') = e10adc3949ba59abbe56e057f20f883e
-- ============================================================
INSERT IGNORE INTO users (id, username, password_hash, display_name, role, is_active, created_at) VALUES
  (1, 'admin', 'e10adc3949ba59abbe56e057f20f883e', '系统管理员', 'admin', 1, NOW() - INTERVAL 30 DAY),
  (2, 'user',  'e10adc3949ba59abbe56e057f20f883e', '林晓雨', 'user', 1, NOW() - INTERVAL 12 DAY),
  (3, 'zhangwei', 'e10adc3949ba59abbe56e057f20f883e', '张伟', 'user', 1, NOW() - INTERVAL 8 DAY);

-- 默认知识库：现有制度文档与会话都归属 id=1 的独立 collection：kb_1。
INSERT IGNORE INTO knowledge_bases (id, name, description, collection_name, created_by, created_at) VALUES
  (1, '企业制度知识库', '公司制度、入职培训、财务报销与信息安全文档', 'kb_1', 1, NOW() - INTERVAL 30 DAY);

-- 示例历史会话：时间分布在近 7 天内，方便管理员首页展示趋势图表。
INSERT IGNORE INTO conversations (id, user_id, knowledge_base_id, title, created_at, updated_at) VALUES
  (1, 2, 1, '入职第一周要做什么', NOW() - INTERVAL 6 DAY, NOW() - INTERVAL 6 DAY),
  (2, 2, 1, '年假与病假规定', NOW() - INTERVAL 4 DAY, NOW() - INTERVAL 4 DAY),
  (3, 3, 1, '差旅住宿报销标准', NOW() - INTERVAL 2 DAY, NOW() - INTERVAL 2 DAY),
  (4, 2, 1, '研发数据保密要求', NOW() - INTERVAL 1 DAY, NOW() - INTERVAL 1 DAY),
  (5, 3, 1, '报销发票开具要求', NOW() - INTERVAL 2 HOUR, NOW() - INTERVAL 2 HOUR);

INSERT IGNORE INTO messages (id, conversation_id, role, content, sources, latency_ms, created_at) VALUES
  (1, 1, 'user', '入职第一周需要完成哪些事项？', NULL, NULL, NOW() - INTERVAL 6 DAY),
  (2, 1, 'assistant', '根据《新员工入职指引》，你需要完成账号开通、办公设备领取、直属导师确认以及信息安全培训这四项基础事项。建议在第一周内与直属主管完成一次试用期目标沟通。[资料1]', JSON_ARRAY(JSON_OBJECT('index', 1, 'document_id', 1, 'title', '新员工入职指引', 'category', '入职培训', 'chunk_index', 0, 'source', '新员工入职指引.md', 'relevance', 0.91, 'excerpt', '入职第一周应完成账号开通、工位与设备领取、导师确认、信息安全培训，并与主管沟通试用期目标。')), 2860, NOW() - INTERVAL 6 DAY + INTERVAL 20 SECOND),

  (3, 2, 'user', '年假怎么申请？病假需要什么材料？', NULL, NULL, NOW() - INTERVAL 4 DAY),
  (4, 2, 'assistant', '年假需提前在 OA 提交申请并经直属主管审批；连续工作满 12 个月可享受带薪年假。病假当天应告知主管，并在返岗后 2 个工作日内补交正规医疗机构出具的病假证明。[资料1]', JSON_ARRAY(JSON_OBJECT('index', 1, 'document_id', 2, 'title', '考勤与休假制度', 'category', '规章制度', 'chunk_index', 0, 'source', '考勤与休假制度.md', 'relevance', 0.9, 'excerpt', '年假需提前在 OA 系统申请并经直属主管审批。病假应在当天告知主管，返岗后 2 个工作日内补交医疗机构证明。')), 3140, NOW() - INTERVAL 4 DAY + INTERVAL 24 SECOND),

  (5, 3, 'user', '去上海出差，住宿费每晚最多能报销多少？', NULL, NULL, NOW() - INTERVAL 2 DAY),
  (6, 3, 'assistant', '上海属于一线城市，住宿费报销上限为每人每晚 600 元。报销时需提供增值税发票和酒店入住水单，超出标准的部分由个人承担。[资料1]', JSON_ARRAY(JSON_OBJECT('index', 1, 'document_id', 3, 'title', '费用报销规范', 'category', '财务制度', 'chunk_index', 1, 'source', '费用报销规范.md', 'relevance', 0.94, 'excerpt', '一线城市（北京、上海、广州、深圳）住宿费上限为每人每晚 600 元，超出部分由个人承担。')), 2990, NOW() - INTERVAL 2 DAY + INTERVAL 18 SECOND),

  (7, 4, 'user', '研发数据可以上传到个人网盘吗？', NULL, NULL, NOW() - INTERVAL 1 DAY),
  (8, 4, 'assistant', '不可以。研发数据属于内部或更高敏感级别的信息，只能存储在经公司批准的系统与设备中，禁止上传至个人网盘、公共邮箱或未授权的大模型服务。[资料1]', JSON_ARRAY(JSON_OBJECT('index', 1, 'document_id', 4, 'title', '信息安全与数据保密规范', 'category', '信息安全', 'chunk_index', 0, 'source', '信息安全与数据保密规范.md', 'relevance', 0.93, 'excerpt', '内部及更高敏感级别数据不得上传至个人网盘、公共邮箱、未经批准的第三方协作平台或大模型服务。')), 3275, NOW() - INTERVAL 1 DAY + INTERVAL 26 SECOND),

  (9, 5, 'user', '报销发票的抬头和提交时限有什么要求？', NULL, NULL, NOW() - INTERVAL 2 HOUR),
  (10, 5, 'assistant', '发票抬头必须为公司全称，并填写正确的纳税人识别号。费用应在发生后 30 天内提交报销；跨年度费用最迟不得晚于次年 1 月 10 日。[资料1]', JSON_ARRAY(JSON_OBJECT('index', 1, 'document_id', 3, 'title', '费用报销规范', 'category', '财务制度', 'chunk_index', 0, 'source', '费用报销规范.md', 'relevance', 0.92, 'excerpt', '发票抬头须为公司全称及正确纳税人识别号。费用原则上应在发生后 30 天内提交，跨年度费用最迟不晚于次年 1 月 10 日。')), 2785, NOW() - INTERVAL 2 HOUR + INTERVAL 19 SECOND);

