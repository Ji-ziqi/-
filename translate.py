# 请注意，本项目仅用于学习和研究，请勿用于商业用途。
# 这个程序的功能是读取origin.json文件，将其中的字幕内容翻译为中文，翻译结果保存到translated.json文件中。
# 作者：HayashiTaki
# 请在121-123行的位置填入自己的APPID、APIKey、APISecret，在key.dat中有提供测试用的key，请节约使用tokens



import _thread as thread
import base64
import datetime
import hashlib
import hmac
import os
import json
import logging
from urllib.parse import urlparse, urlencode
from wsgiref.handlers import format_date_time
from time import mktime
import ssl
import websocket

# 设置日志记录
logging.basicConfig(level=logging.DEBUG, format='%(asctime)s - %(levelname)s - %(message)s')  # 配置日志格式和级别
logger = logging.getLogger(__name__)  # 获取当前模块的日志记录器

answer = ""
text = []

class Ws_Param(object):
    def __init__(self, APPID, APIKey, APISecret, Spark_url):
        self.APPID = APPID
        self.APIKey = APIKey
        self.APISecret = APISecret
        self.host = urlparse(Spark_url).netloc
        self.path = urlparse(Spark_url).path
        self.Spark_url = Spark_url

    def create_url(self):
        now = datetime.datetime.now()
        date = format_date_time(mktime(now.timetuple()))
        signature_origin = "host: " + self.host + "\n"
        signature_origin += "date: " + date + "\n"
        signature_origin += "GET " + self.path + " HTTP/1.1"
        signature_sha = hmac.new(self.APISecret.encode('utf-8'), signature_origin.encode('utf-8'),
                                 digestmod=hashlib.sha256).digest()
        signature_sha_base64 = base64.b64encode(signature_sha).decode(encoding='utf-8')
        authorization_origin = f'api_key="{self.APIKey}", algorithm="hmac-sha256", headers="host date request-line", signature="{signature_sha_base64}"'
        authorization = base64.b64encode(authorization_origin.encode('utf-8')).decode(encoding='utf-8')
        v = {"authorization": authorization, "date": date, "host": self.host}
        url = self.Spark_url + '?' + urlencode(v)
        logger.debug(f"Generated URL: {url}")  # 记录生成的 URL
        return url


def on_error(ws, error):
    logger.error(f"WebSocket error: {error}")  # 记录错误信息

def on_close(ws, one, two):
    logger.info("WebSocket connection closed.")  # 记录连接关闭

def on_open(ws):
    logger.info("WebSocket connection opened.")  # 记录连接成功
    thread.start_new_thread(run, (ws,))

def run(ws, *args):
    data = json.dumps(gen_params(appid=ws.appid, domain=ws.domain, question=ws.question))
    logger.debug(f"Sending data: {data}")  # 记录发送的数据
    ws.send(data)

def on_message(ws, message):
    global answer
    data = json.loads(message)
    code = data['header']['code']
    if code != 0:
        logger.error(f"Error code: {code}")  # 记录错误代码
        ws.close()
    else:
        choices = data["payload"]["choices"]
        status = choices["status"]
        text = choices['text'][0]
        if ('content' in text and '' != text['content']):
            answer += text["content"]
        if status == 2:
            ws.close()

def gen_params(appid, domain, question):
    data = {
        "header": {"app_id": appid, "uid": "1234"},
        "parameter": {
            "chat": {"domain": domain, "temperature": 1.2, "max_tokens": 32768}
        },
        "payload": {"message": {"text": question}}
    }
    return data

def main(appid, api_key, api_secret, Spark_url, domain, question):
    logger.info("Starting WebSocket connection...")  # 记录连接开始
    wsParam = Ws_Param(appid, api_key, api_secret, Spark_url)
    websocket.enableTrace(False)
    wsUrl = wsParam.create_url()
    ws = websocket.WebSocketApp(wsUrl, on_message=on_message, on_error=on_error, 
                                on_close=on_close, on_open=on_open)
    ws.appid = appid
    ws.question = question
    ws.domain = domain
    logger.info("Running WebSocket app.")  # 记录 WebSocket 运行状态
    ws.run_forever(sslopt={"cert_reqs": ssl.CERT_NONE})

def translate_sentence(sentence, appid, api_key, api_secret, Spark_url, domain, allText):
    global answer, text
    answer = ""
    text = []
    preStr = "你是一个翻译机器人，需要将用户发送给你的句子翻译为英语。冒号后面的部分是用户发给你的句子，你只需要将冒号后面的部分的文字翻译为英语，并回复给我。你可以有思维链，但是正式回答中除了冒号后面部分的文字的英语以外不可以有别的内容。请注意用户发给你的句子是由上下文的，需要结合上下文翻译。上下文如下“"+allText+"”这是用户发给你的内容："
    InputWithPre = preStr + sentence
    question = [{"role": "user", "content": InputWithPre}]
    logger.info(f"Translating sentence: {sentence}")  # 记录翻译的句子
    main(appid, api_key, api_secret, Spark_url, domain, question)
    return answer.strip()

def concatenate_subtitles(json_file):
    # 读取origin.json文件
    with open(json_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    # 拼接所有的字幕
    concatenated_text = ""
    for subtitle in data["subtitles"]:
        # 获取每条字幕的original内容并拼接
        concatenated_text += subtitle["original"] + " "
    logger.debug("Concatenated all subtitles.")  # 记录字幕拼接完成
    return concatenated_text.strip()  # 去掉最后的空格

if __name__ == '__main__':
    appid = "3cf11df8"  # 填写控制台中获取的 APPID 信息
    api_secret = "ZjhiOThhNTFlNmI2ODNjNjg2ZGYxMDFk"  # 填写控制台中获取的 APISecret 信息
    api_key = "fb1574c445bedf769b7f8377e33ff534"  # 填写控制台中获取的 APIKey 信息
    domain = "x1"
    Spark_url = "wss://spark-api.xf-yun.com/v1/x1"

    script_dir = os.path.dirname(os.path.abspath(__file__))  # 获取当前脚本所在目录
    json_file = os.path.join(script_dir, 'origin.json')  # 拼接文件路径
    json_translated = os.path.join(script_dir, 'translated.json')  # 拼接translated.json文件路径
    allText = concatenate_subtitles(json_file)

    # 读取字幕文件
    with open(json_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    # 翻译每一句
    for sub in data["subtitles"]:
        sub["translated"] = translate_sentence(sub["original"], appid, api_key, api_secret, Spark_url, domain, allText)

    # 保存结果
    with open(json_translated, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

    logger.info("翻译完成")  # 记录翻译完成
