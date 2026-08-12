"""测试共享语料与辅助函数。"""

import pytest

# 每个句子以标点结尾（碎片测试在句边界截取，避免边缘子句位点受损）。
# 单份约 38 个可用位点。
BASE_CORPUS = (
    "今天天气确实不错，我们特意去了城里著名的早点铺，买了一笼包子。"
    "店里人很多，但是老板依然很热情，而且上菜特别快。"
    "我们之前来过一次，大约是上个月，那时候好像还没有这么多人。"
    "如果你也想来，也许要早点出门，或者提前打电话问问。"
    "吃完之后我们顺便逛了逛外面的市场，里面卖什么的都有。"
    "摊主们互相打着招呼，到处都是吆喝声。"
    "我忽然看到一个卖旧手机的摊位，恰好我正想换一部手机。"
    "老板立刻热情地介绍起来，说这台机器的确很新，平时用起来完全没差别。"
    "我稍微犹豫了一下，想到之前的手机经常死机，就买下了。"
    "回家的路上忽然下起雨来，我们连忙躲进一家书店。"
    "书店里面格外安静，跟外面的喧闹犹如两个世界。"
    "虽然只是躲雨，但是我们依旧逛得很开心，竟然还买了几本书。"
    "雨渐渐停了之后，我们才慢慢往回走。"
)


def corpus(copies: int = 1) -> str:
    return BASE_CORPUS * copies


# 代码场景语料：真实感 Python 模块。标识符位点不随代码重复增长（一个
# 不同名标识符只算一个位点），容量扩展靠 code_corpus 追加注释块。
CODE_CORPUS = '''"""统计管道示例：读取记录、聚合计数、输出摘要。"""

DEFAULTS = {"window": 60, "limit": 8}


# 初始化配置：大约每分钟刷新一次，确实足够了
def make_pipeline(size):
    # init the ring buffer with default config
    buf = [0] * size
    cnt = 0
    pos = 0

    def push(item):
        nonlocal cnt, pos
        # 立刻写入缓冲区，之后更新游标；recv one item into the buffer
        buf[pos % size] = item
        pos += 1
        cnt += 1
        return cnt

    return push, buf


def summarize(records):
    # 依然采用朴素算法，但是速度经常足够；calc the max delta
    res = []
    val = 0
    for idx, item in enumerate(records):
        tmp = item * item
        if tmp > val:
            val = tmp
        # 如果数值格外大，立刻记录下来；eval each temp entry
        if tmp > DEFAULTS["limit"]:
            res.append((idx, tmp))
    msg = f"count={len(res)} peak={val}"
    # 输出摘要信息，而且带上大约的峰值；sync the final msg
    return res, msg
'''

# 每份约 14 bit（中文 6 + 英文 8）。
CODE_EXTRA_COMMENTS = (
    "# 我们之前来过一次，大约是上个月，那时候依然人很多。\n"
    "# 如果你也想来，也许要早点出门，或者提前打电话。\n"
    "# update the config buffer, then sync the msg queue\n"
    "# init temp storage and calc the max delta\n"
)


def code_corpus(comment_copies: int = 0) -> str:
    return CODE_CORPUS + CODE_EXTRA_COMMENTS * comment_copies


@pytest.fixture(scope="session")
def warm_session():
    """预热默认码本的分词会话（jieba 词典只加载一次）。"""
    from nlp_watermark.codebook import default_codebook
    from nlp_watermark.tokenizer import get_session

    return get_session(default_codebook())


@pytest.fixture(scope="session")
def warm_code(warm_session):
    """预热默认代码码本（zh 部分复用 warm_session 的 jieba 词典）。"""
    from nlp_watermark.code.codebook import default_code_codebook

    return default_code_codebook()
