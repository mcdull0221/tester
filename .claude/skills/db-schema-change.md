# 数据库 Schema 变更技能

当需要给 SQLite 表添加字段时，按以下模板操作。

## 模板（3 步）

### Step 1: 更新 Store 类

```python
# src/storage/xxx_store.py

# 1a. CREATE_TABLE_SQL 中加字段
CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS table_name (
    ...
    new_column TEXT DEFAULT '',    -- 新增
);

# 1b. _migrations 列表追加
_migrations = [
    (N, "add xxx column", "ALTER TABLE table_name ADD COLUMN new_column TEXT DEFAULT '';"),
]

# 1c. insert/insert_from_result 方法加参数
def insert(self, *, ..., new_column: str = "") -> str:
    self._conn.execute("INSERT INTO ... VALUES (?, ..., ?)", (...))
```

### Step 2: 更新 Model 类

```python
# src/storage/case_model.py

@dataclass
class XxxModel:
    ...
    new_column: str = ""    # 新增字段

    def to_dict(self) -> dict:
        return { ..., 'new_column': self.new_column }

    @classmethod
    def from_dict(cls, d: dict) -> 'XxxModel':
        return cls(..., new_column=d.get('new_column', ''))
```

### Step 3: 更新 get/list 查询

```python
# 确保 SELECT 查询包含新字段
# dict(row) 会自动包含（因为 row_factory = sqlite3.Row）
```

## 迁移规则

- 迁移版本号从当前最大值 +1 开始
- SQL 语句用 `ALTER TABLE ... ADD COLUMN ... DEFAULT ...`
- `DEFAULT` 值必须与 Model 默认值一致
- SQLite 不支持 `ALTER COLUMN`，字段类型一旦创建不可改
- 迁移框架自动处理 `duplicate column` 错误（幂等）

## JSON 字段约定

存储 dict/list 的字段用 TEXT + JSON 序列化：

```python
# 写入
json.dumps(value, ensure_ascii=False)

# 读取
json.loads(raw_value) if raw_value else default_value
```

## 验证

```bash
# 查看表结构
sqlite3 data/platform.db "PRAGMA table_info(table_name);"

# 确认迁移版本
sqlite3 data/platform.db "SELECT * FROM _schema_versions WHERE store_name='StoreName';"

# 运行测试
pytest tests/ -q --tb=short
```
