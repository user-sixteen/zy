-- ============================================================
-- 已有项目的多知识库升级脚本（MySQL 8）
-- 适用于已经执行过旧版 init.sql 的数据库，只需执行一次。
-- 执行后：新增 knowledge_bases 表，把现有文档与会话归属默认知识库 id=1。
-- 对应的 Chroma 旧 collection 迁移请随后运行 server/migrate_chroma_collections.py。
-- ============================================================

USE db_enterprise_qa;
SET NAMES utf8mb4;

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

INSERT IGNORE INTO knowledge_bases (id, name, description, collection_name, created_by, created_at) VALUES
  (1, '企业制度知识库', '公司制度、入职培训、财务报销与信息安全文档', 'kb_1', 1, NOW() - INTERVAL 30 DAY);

ALTER TABLE documents
  ADD COLUMN knowledge_base_id INT UNSIGNED NOT NULL DEFAULT 1 COMMENT '所属知识库编号' AFTER id,
  ADD KEY idx_documents_knowledge_base_id (knowledge_base_id),
  ADD CONSTRAINT fk_documents_knowledge_base FOREIGN KEY (knowledge_base_id) REFERENCES knowledge_bases (id) ON DELETE RESTRICT;

ALTER TABLE conversations
  ADD COLUMN knowledge_base_id INT UNSIGNED NOT NULL DEFAULT 1 COMMENT '本轮会话使用的知识库编号' AFTER user_id,
  ADD KEY idx_conversations_knowledge_base_id (knowledge_base_id),
  ADD CONSTRAINT fk_conversations_knowledge_base FOREIGN KEY (knowledge_base_id) REFERENCES knowledge_bases (id) ON DELETE RESTRICT;

UPDATE documents SET knowledge_base_id = 1;
UPDATE conversations SET knowledge_base_id = 1;

