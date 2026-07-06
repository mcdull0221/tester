"""VL (Vision Language) 分析结果缓存"""
import time
import hashlib
import json
from typing import Optional, Dict, Any
from dataclasses import dataclass, field


@dataclass
class CacheEntry:
    """缓存条目"""
    result: Dict[str, Any]
    timestamp: float
    ttl: float = 300  # 默认 5 分钟


class VLCache:
    """VL 分析结果缓存，避免重复调用"""
    
    def __init__(self, ttl: int = 300, max_size: int = 100):
        """
        Args:
            ttl: 缓存过期时间（秒），默认 5 分钟
            max_size: 最大缓存条目数
        """
        self._cache: Dict[str, CacheEntry] = {}
        self._ttl = ttl
        self._max_size = max_size
        self._hits = 0
        self._misses = 0
    
    def _make_key(self, url: str, query: str) -> str:
        """生成缓存键"""
        # 使用 URL 和查询内容的哈希
        content = f"{url}|{query}"
        return hashlib.md5(content.encode()).hexdigest()
    
    def get(self, url: str, query: str) -> Optional[Dict[str, Any]]:
        """获取缓存的 VL 分析结果"""
        key = self._make_key(url, query)
        entry = self._cache.get(key)
        
        if entry is None:
            self._misses += 1
            return None
        
        # 检查是否过期
        if time.time() - entry.timestamp > self._ttl:
            del self._cache[key]
            self._misses += 1
            return None
        
        self._hits += 1
        return entry.result
    
    def set(self, url: str, query: str, result: Dict[str, Any]):
        """缓存 VL 分析结果"""
        # 如果缓存已满，删除最旧的条目
        if len(self._cache) >= self._max_size:
            self._evict_oldest()
        
        key = self._make_key(url, query)
        self._cache[key] = CacheEntry(
            result=result,
            timestamp=time.time(),
            ttl=self._ttl
        )
    
    def _evict_oldest(self):
        """删除最旧的缓存条目"""
        if not self._cache:
            return
        
        # 找到最旧的条目
        oldest_key = min(self._cache.keys(), key=lambda k: self._cache[k].timestamp)
        del self._cache[oldest_key]
    
    def clear(self):
        """清空缓存"""
        self._cache.clear()
        self._hits = 0
        self._misses = 0
    
    def stats(self) -> Dict[str, Any]:
        """获取缓存统计"""
        total = self._hits + self._misses
        hit_rate = self._hits / total if total > 0 else 0
        return {
            "size": len(self._cache),
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate": f"{hit_rate:.1%}",
        }


# 全局缓存实例
vl_cache = VLCache(ttl=300, max_size=100)
