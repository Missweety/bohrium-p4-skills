# 已运行的合成本地示例

同名 a/run.txt、b/run.txt 映射到同一目标后，两份均按各自原哈希落库；第二份使用哈希后缀。4份普通文件均verified，1个symlink跳过。二进制文件复制可核但文本不可读，状态partial。

输入为两份不同正文的同名文本、一份Tris文档改名副本、二进制和符号链接，元数据显式提供项目/年份。内容是人工构造的接口测试。

# 入库报告

状态 partial

{
  "status": "partial",
  "files": [
    {
      "source": "duplicate.txt",
      "destination": "<TEMP>/archive/files/duplicate.txt",
      "sha256": "37b85d9d9a31aaf41a071c8b65dcfbaa2db8a263123e3f620eca50c91a91a37f",
      "action": "verified_existing",
      "verified": true
    },
    {
      "source": "opaque.bin",
      "destination": "<TEMP>/archive/files/opaque.bin",
      "sha256": "ba778c0261008c8f71ae4061ad0162ffcbe63b52c91f89f236738131d1217ec7",
      "action": "verified_existing",
      "verified": true
    },
    {
      "source": "a/run.txt",
      "destination": "<TEMP>/archive/files/project/run.txt",
      "sha256": "0453b862789ccb730be386e2ba0216a8266894a0cf66a6a8f51836aa5e6ed542",
      "action": "verified_existing",
      "verified": true
    },
    {
      "source": "b/run.txt",
      "destination": "<TEMP>/archive/files/project/run-37b85d9d9a31.txt",
      "sha256": "37b85d9d9a31aaf41a071c8b65dcfbaa2db8a263123e3f620eca50c91a91a37f",
      "action": "verified_existing",
      "verified": true
    }
  ],
  "failures": [],
  "duplicates": [
    {
      "sha256": "37b85d9d9a31aaf41a071c8b65dcfbaa2db8a263123e3f620eca50c91a91a37f",
      "paths": [
        "duplicate.txt",
        "b/run.txt"
      ]
    }
  ],
  "versions": [
    {
      "new": "duplicate.txt",
      "old": "b/run.txt",
      "relation": "same_content_alias",
      "basis": "explicit companion metadata; not inferred from filename or mtime"
    }
  ],
  "uncertainty": [
    {
      "path": "link.txt",
      "error": "file_symlink_skipped"
    },
    {
      "path": "opaque.bin",
      "scope": "text",
      "error": "ValueError: binary/unsupported text format; catalogued with hash"
    }
  ],
  "change_log": [
    {
      "source": "duplicate.txt",
      "destination": "<TEMP>/archive/files/duplicate.txt",
      "sha256": "37b85d9d9a31aaf41a071c8b65dcfbaa2db8a263123e3f620eca50c91a91a37f",
      "action": "verified_existing",
      "verified": true
    },
    {
      "source": "opaque.bin",
      "destination": "<TEMP>/archive/files/opaque.bin",
      "sha256": "ba778c0261008c8f71ae4061ad0162ffcbe63b52c91f89f236738131d1217ec7",
      "action": "verified_existing",
      "verified": true
    },
    {
      "source": "a/run.txt",
      "destination": "<TEMP>/archive/files/project/run.txt",
      "sha256": "0453b862789ccb730be386e2ba0216a8266894a0cf66a6a8f51836aa5e6ed542",
      "action": "verified_existing",
      "verified": true
    },
    {
      "source": "b/run.txt",
      "destination": "<TEMP>/archive/files/project/run-37b85d9d9a31.txt",
      "sha256": "37b85d9d9a31aaf41a071c8b65dcfbaa2db8a263123e3f620eca50c91a91a37f",
      "action": "verified_existing",
      "verified": true
    }
  ],
  "recovery": "Original sources are retained. Rebuild destination from catalog and verify hashes; investigate failed rows individually."
}


## 同输入机械对照

文件名去重会把同名的两份不同内容误并，同时漏掉改名副本。本次内容哈希分出1组改名重复，4个文件保留；未测LLM基线耗时或正式得分。
