# 文件夹转 Markdown 工具（离线版）

基于微软 [MarkItDown](https://github.com/microsoft/markitdown) 0.1.9 打包的 Windows 单文件 exe。
**完全离线运行**：不需要联网，不需要安装 Python 或任何运行环境。

## 用法

1. 双击 `markitdown-folder.exe`
2. 在弹出的对话框里选择要转换的文件夹
3. 转换结果输出到同目录下的 `<文件夹名>_md` 文件夹，**目录结构与原文件夹一致**
4. 转换完成后窗口会停住，显示成功/跳过/失败的统计，按回车关闭

也可以把文件夹**拖到 exe 图标上**直接转换；或命令行运行：

```
markitdown-folder.exe <输入文件夹> [输出文件夹]
```

输出文件夹根目录有一份 `_conversion_log.txt`，记录每个文件的处理结果。

## 支持的格式

| 类别 | 扩展名 |
| --- | --- |
| 文档 | pdf, docx, pptx, xlsx, xls, msg（Outlook 邮件）, epub |
| 网页/数据 | html, htm, csv, tsv, json, xml, txt |
| 图片 | jpg, png, gif, bmp, tif, webp（仅提取 EXIF 元数据） |
| 其他 | zip（把压缩包内文件内容合并成一个 md）, md（原样复制） |

## 不支持 / 注意事项

- **老格式 .doc / .ppt 不支持**（.docx / .pptx 才行；.xls 可以）
- **扫描版 PDF 没有 OCR**：纯图片 PDF 转出来是空的或只有零星文字。OCR 需要联网的云服务或大模型，与本工具的离线定位冲突，未包含
- 音频转文字（mp3/wav）、YouTube、Azure 文档服务都需要联网，未包含
- 同一目录下同名文件（如 `report.docx` 和 `report.xlsx`）不会互相覆盖：先转的叫 `report.md`，后转的叫 `report__xlsx.md`
- 不支持的格式会直接跳过，并在日志里计数

## 构建

Windows exe 由 GitHub Actions（windows-latest + PyInstaller）构建，见 `.github/workflows/build.yml`。
本地逻辑测试：`python app.py <输入文件夹> [输出文件夹]`（需先 `pip install -r requirements.txt`）。
