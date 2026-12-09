import os, re, json, base64
import webbrowser
import threading
from flask import Flask, request, jsonify, render_template_string, send_from_directory

app = Flask(__name__)
CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'llm_config.json')

HTML = """<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<title>JANITOR — Card &amp; Lorebooks Download</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&family=Unbounded:wght@400;500;600&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<link rel="manifest" href="/static/manifest.json">
<meta name="theme-color" content="#13101f">
<meta name="apple-mobile-web-app-capable" content="yes">
<style>
:root{
  color-scheme:dark;
  --bg:#13101f;
  --ink:#e9e4f5; --muted:#a39bc2; --muted-2:#7d759e;
  --rose:#c79aae; --rose-soft:#dcb6c6; --rose-d:#a97a8f;
  --lav:#8e82c9; --lav-d:#6f64ad;
  --glass:rgba(255,255,255,0.055); --glass-2:rgba(255,255,255,0.025);
  --glass-hover:rgba(255,255,255,0.10);
  --border:rgba(199,154,174,0.30);
  --border-strong:rgba(220,182,198,0.55);
  --ring:rgba(199,154,174,0.22);
  --ok:#8fcf9f;
  --font:'Manrope','Segoe UI',system-ui,-apple-system,sans-serif;
  --display:'Unbounded','Manrope',sans-serif;
  --mono:'JetBrains Mono','SFMono-Regular',Consolas,monospace;
  --radius-lg:24px; --radius-md:16px; --radius-sm:12px;
}
*{box-sizing:border-box}
html,body{min-height:100%;margin:0;padding:0;font-family:var(--font);color:var(--ink)}
body{min-height:100vh;background:var(--bg);position:relative;overflow-x:hidden}

body::before,body::after{content:"";position:fixed;inset:-20%;z-index:0;pointer-events:none;filter:blur(60px)}
body::before{
  background:
    radial-gradient(circle 520px at 12% 8%,rgba(199,154,174,0.38),transparent 70%),
    radial-gradient(circle 620px at 88% 18%,rgba(112,96,200,0.42),transparent 70%),
    radial-gradient(circle 560px at 70% 92%,rgba(176,128,160,0.30),transparent 70%);
  animation:drift1 26s ease-in-out infinite alternate}
body::after{
  background:
    radial-gradient(circle 600px at 6% 85%,rgba(92,82,178,0.42),transparent 70%),
    radial-gradient(circle 460px at 48% 38%,rgba(150,126,214,0.20),transparent 70%),
    radial-gradient(circle 380px at 95% 60%,rgba(214,160,186,0.22),transparent 70%);
  animation:drift2 32s ease-in-out infinite alternate}
@keyframes drift1{from{transform:translate3d(0,0,0) scale(1)}to{transform:translate3d(3%,4%,0) scale(1.08)}}
@keyframes drift2{from{transform:translate3d(0,0,0) scale(1.05)}to{transform:translate3d(-4%,-3%,0) scale(1)}}
@media (prefers-reduced-motion:reduce){body::before,body::after{animation:none}}

.app{position:relative;z-index:1;min-height:100vh;width:100%;max-width:1240px;margin:0 auto;
  display:flex;flex-direction:column;padding:clamp(20px,3.4vw,52px)}
.app-header{display:flex;flex-direction:column;align-items:center;text-align:center;gap:10px;
  margin-bottom:clamp(24px,3.6vw,46px)}
.app-header h1{margin:0;font-family:var(--display);font-size:clamp(26px,3.4vw,42px);font-weight:500;letter-spacing:7px;
  padding-left:7px;background:linear-gradient(120deg,#e9e4f5 10%,var(--rose-soft) 60%,var(--rose) 100%);
  -webkit-background-clip:text;background-clip:text;color:transparent}
.app-header .subtitle{margin:0;font-size:12px;letter-spacing:3px;color:var(--muted);text-transform:uppercase;font-weight:600}

.tabs{display:flex;justify-content:center;gap:15px;margin-bottom:20px;position:relative;z-index:1}
.tab-btn{padding:12px 24px;background:rgba(255,255,255,0.03);border:1px solid var(--border);border-radius:12px;color:var(--muted);cursor:pointer;font-weight:600;transition:0.3s;font-family:var(--font);font-size:14px}
.tab-btn:hover{background:rgba(255,255,255,0.08);color:var(--ink)}
.tab-btn.active{background:rgba(199,154,174,0.15);color:var(--rose-soft);border-color:var(--rose-soft);box-shadow:0 0 15px rgba(199,154,174,0.2)}
.tab-content{display:none; flex-direction:column; width:100%}
.tab-content.active{display:flex;}

.grid{flex:1;display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,0.85fr);gap:clamp(16px,2vw,26px);align-items:stretch}
@media (max-width:860px){.grid{grid-template-columns:1fr}}
.col{display:flex;flex-direction:column;gap:clamp(16px,2vw,22px);min-width:0}

.panel{position:relative;display:flex;flex-direction:column;
  background:linear-gradient(160deg,var(--glass),var(--glass-2));
  border:1px solid var(--border);border-radius:var(--radius-lg);
  backdrop-filter:blur(26px) saturate(150%);-webkit-backdrop-filter:blur(26px) saturate(150%);
  box-shadow:0 20px 50px -20px rgba(0,0,0,0.55),inset 0 1px 0 rgba(255,255,255,0.10);
  padding:clamp(18px,2.2vw,28px)}
.col .panel:last-child{flex:1}
.panel-title{display:flex;align-items:center;gap:8px;font-size:11px;font-weight:700;letter-spacing:2px;
  text-transform:uppercase;color:var(--rose-soft);margin:0 0 18px}

.field{margin-bottom:16px}
.field:last-child{margin-bottom:0}
.field-label-row{display:flex;align-items:center;gap:8px;margin-bottom:8px}
label{display:block;font-size:12px;font-weight:600;color:var(--ink);letter-spacing:0.3px;margin-bottom:8px}

input[type="text"], textarea{width:100%;padding:13px 16px;border:1px solid var(--border);border-radius:var(--radius-md);
  background:rgba(10,8,22,0.38);color:var(--ink);font-family:var(--font);font-size:13.5px;transition:all .2s ease;
  box-shadow:inset 0 2px 8px rgba(0,0,0,0.25)}
textarea{resize:vertical;min-height:130px;line-height:1.5}
input[type="text"]::placeholder, textarea::placeholder{color:var(--muted-2)}
input[type="text"]:focus, textarea:focus{outline:none;border-color:var(--border-strong);background:rgba(10,8,22,0.55);
  box-shadow:0 0 0 4px var(--ring)}

button{display:flex;align-items:center;justify-content:center;gap:10px;
  background:transparent;color:var(--rose-soft);border:1px solid var(--rose);
  padding:13px 16px;font-size:12px;font-weight:600;letter-spacing:1.4px;text-transform:uppercase;
  border-radius:8px;cursor:pointer;width:100%;font-family:var(--font);transition:all .2s ease;
  box-shadow:none}
button svg{width:15px;height:15px;flex:none}
button:hover{background:rgba(199,154,174,0.07);color:#f1d9e3;border-color:var(--rose-soft);
  box-shadow:0 0 18px -4px rgba(199,154,174,0.45),inset 0 0 12px -6px rgba(199,154,174,0.5)}
button:active{background:rgba(199,154,174,0.12)}
button:focus-visible{outline:none;box-shadow:0 0 0 3px var(--ring)}

.btn-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.btn-row{display:flex;gap:10px}
@media (max-width:460px){.btn-grid{grid-template-columns:1fr}.btn-row{flex-direction:column}}

.api-box{padding:16px;border-radius:var(--radius-md);background:rgba(255,255,255,0.04);
  border:1px solid var(--border);margin-top:4px}
.api-box input[type="text"]{margin-bottom:10px}
.api-box input[type="text"]:last-of-type{margin-bottom:12px}
.field input[type="text"]{margin-bottom:10px}

.radio-row{display:flex;gap:18px;margin-top:4px;flex-wrap:wrap}
.radio-pill{display:flex;align-items:center;gap:7px;font-size:13px;font-weight:500;color:var(--ink);cursor:pointer;margin:0}
.radio-pill input[type="radio"]{accent-color:var(--rose);width:15px;height:15px;cursor:pointer}

.help-icon{display:inline-flex;align-items:center;justify-content:center;width:20px;height:20px;border-radius:50%;
  background:rgba(255,255,255,0.07);border:1px solid var(--border);color:var(--rose-soft);
  font-size:12px;font-weight:700;cursor:pointer;transition:all .18s;flex:none}
.help-icon:hover{transform:scale(1.12);border-color:var(--border-strong);box-shadow:0 0 14px -2px rgba(199,154,174,0.5)}

#log, #log-new{flex:1;height:0;min-height:220px;background:rgba(8,6,18,0.45);padding:16px;border-radius:var(--radius-md);font-family:var(--mono);
  overflow-y:auto;color:var(--ink);border:1px solid var(--border);
  font-size:12px;line-height:1.6;white-space:pre-wrap;word-wrap:break-word;
  box-shadow:inset 0 2px 10px rgba(0,0,0,0.35)}
#log::-webkit-scrollbar, #log-new::-webkit-scrollbar{width:5px}
#log::-webkit-scrollbar-thumb, #log-new::-webkit-scrollbar-thumb{background:var(--rose-d);border-radius:3px}
.dot-indicator{display:inline-block;width:8px;height:8px;border-radius:50%;
  background:var(--ok);box-shadow:0 0 10px rgba(143,207,159,0.8);margin-right:8px}

.app-footer{display:flex;align-items:center;justify-content:center;gap:14px;margin-top:clamp(24px,3vw,40px);
  font-size:11.5px;letter-spacing:2px;text-transform:uppercase;color:var(--muted-2);font-weight:600}
.app-footer::before,.app-footer::after{content:"";height:1px;width:clamp(30px,10vw,120px);
  background:linear-gradient(90deg,transparent,var(--border))}
.app-footer::after{transform:scaleX(-1)}

.modal-overlay{display:none;position:fixed;inset:0;background:rgba(8,6,18,0.55);
  backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);z-index:1000;justify-content:center;align-items:center;padding:20px}
.modal-box{background:linear-gradient(160deg,rgba(40,33,66,0.82),rgba(24,19,42,0.88));
  border:1px solid var(--border);border-radius:var(--radius-lg);padding:28px;width:100%;max-width:520px;
  backdrop-filter:blur(26px);-webkit-backdrop-filter:blur(26px);
  max-height:88vh;overflow-y:auto;box-shadow:0 30px 70px -20px rgba(0,0,0,0.7),inset 0 1px 0 rgba(255,255,255,0.10);color:var(--ink)}
.modal-title{font-weight:800;font-size:15px;margin-bottom:16px;text-transform:uppercase;letter-spacing:2px;
  text-align:center;color:var(--rose-soft)}
.modal-text{font-size:13px;line-height:1.7;margin-bottom:22px;color:var(--ink)}
.modal-text code{background:rgba(199,154,174,0.14);padding:3px 6px;border-radius:6px;font-family:var(--mono);color:var(--rose-soft)}
.modal-text b{color:var(--rose-soft)}
.modal-text .step-block{margin-bottom:16px}
.modal-text .step-block:last-child{margin-bottom:0}
.lightbox{display:none;position:fixed;inset:0;background:rgba(8,6,18,0.88);z-index:2000;
  justify-content:center;align-items:center;cursor:zoom-out;backdrop-filter:blur(8px)}
.lightbox img{max-width:95%;max-height:95%;border-radius:16px;box-shadow:0 20px 50px rgba(0,0,0,0.6);object-fit:contain}
</style>
</head>
<body>
<div class="app">
    <div class="app-header">
        <h1>JANITOR</h1>
        <p class="subtitle">Card &amp; Lorebooks Download</p>
    </div>

    <!-- ВКЛАДКА 1: СТАРАЯ -->
    <div id="tab-old" class="tab-content active" style="display: flex;">
        <div class="grid">
                        <div class="col">
                <!-- 1. ИСТОЧНИК -->
                <div class="panel">
                    <p class="panel-title">Источник</p>
                    <div class="field">
                        <label>URL Бота или Лорбука</label>
                        <input type="text" id="botId" placeholder="Вставь URL бота или скрипта...">
                    </div>
                    <div class="field" style="margin-bottom:0;">
                        <div class="field-label-row">
                            <label style="margin-bottom:0;">Ваш Токен (Опционально)</label>
                            <div class="help-icon" onclick="showHelp()" title="Где взять токен?">?</div>
                        </div>
                        <input type="text" id="userToken" placeholder="Вставьте токен (вручную)">
                        <div class="btn-row" style="margin-top: 10px;">
                            <button onclick="grabToken()">
                                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12a9 9 0 1 0 9-9"/><path d="M3 4v5h5"/></svg>
                                Автопоиск
                            </button>
                            <button onclick="saveToken()">
                                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2Z"/><path d="M17 21v-8H7v8"/><path d="M7 3v5h8"/></svg>
                                Сохранить
                            </button>
                        </div>
                    </div>
                </div>

                <!-- 2. ИЗВЛЕЧЕНИЕ (В 2 КОЛОНКИ) -->
                <div class="panel">
                    <p class="panel-title">Извлечение (Карточка + Лор)</p>
                    <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 15px;">
                        <!-- Левая колонка: Открытая -->
                        <div style="display: flex; flex-direction: column; gap: 10px;">
                            <div style="font-size:11px; font-weight:700; color:var(--rose-soft); text-align:center; text-transform:uppercase; letter-spacing:1px; margin-bottom:4px;">Открытая</div>
                            <button onclick="extractAll('public','public')">+ Откр. лор</button>
                            <button onclick="extractAll('public','private')" class="primary">+ Закр. лор</button>
                        </div>
                        <!-- Правая колонка: Закрытая -->
                        <div style="display: flex; flex-direction: column; gap: 10px;">
                            <div style="font-size:11px; font-weight:700; color:var(--rose-soft); text-align:center; text-transform:uppercase; letter-spacing:1px; margin-bottom:4px;">Закрытая</div>
                            <button onclick="extractAll('private','public')">+ Откр. лор</button>
                            <button onclick="extractAll('private','private')" class="primary">+ Закр. лор</button>
                        </div>
                    </div>
                </div>

                <!-- 3. РАЗДЕЛЬНОЕ СКАЧИВАНИЕ -->
                <div class="panel">
                    <p class="panel-title">Раздельное скачивание</p>
                    <div class="btn-grid" style="margin-bottom: 10px;">
                        <button onclick="extractAll('public','none')">Только карточка (Откр.)</button>
                        <button onclick="extractAll('private','none')" class="primary">Только карточка (Закр.)</button>
                    </div>
                    <button onclick="extractAll('public','public')" style="margin-bottom: 10px;">
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
                        Скачать лорбук по ссылке (Откр.)
                    </button>
                    <button onclick="extractChatLore()" class="primary">
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>
                        Забрать лор из чата (Закр.)
                    </button>
                </div>
            </div>

            <div class="col">
                <div class="panel">
                    <p class="panel-title">Настройки API (LLM)</p>
                    <div class="field">
                        <input type="text" id="llmEndpoint" placeholder="Endpoint" value="{{ endpoint }}">
                        <input type="text" id="llmApiKey" placeholder="API Key" value="{{ api_key }}">
                        <input type="text" id="llmModel" placeholder="Model" value="{{ model }}">
                        <button onclick="saveLLMConfig()" class="ghost" style="margin-bottom:14px;">
                            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2Z"/><path d="M17 21v-8H7v8"/><path d="M7 3v5h8"/></svg>
                            Сохранить настройки API
                        </button>
                        <div class="radio-row">
                            <label class="radio-pill">
                                <input type="radio" name="kwMethod" value="nlp" checked> Ручной ввод
                            </label>
                            <label class="radio-pill">
                                <input type="radio" name="kwMethod" value="llm"> (через API)
                            </label>
                        </div>
                    </div>
                </div>

                <div class="panel">
                    <p class="panel-title"><span class="dot-indicator"></span>Терминал</p>
                    <div id="log">Система готова. Ожидаю ввода.</div>
                </div>
            </div>
        </div>
    </div>
</div>

<div id="helpModal" class="modal-overlay" onclick="if(event.target===this) hideHelp()">
    <div class="modal-box">
        <div class="modal-title">Как получить токен</div>
        <div class="modal-text">
            <div class="step-block">
                <b>Вручную (через Сеть):</b><br>
                1. На сайте janitorai.com нажмите <b>F12</b>.<br>
                2. Перейдите во вкладку <b>Network (Сеть)</b>, выберите фильтр <b>Fetch/XHR</b> и обновите страницу (F5).<br>
                3. Кликните на любой запрос в списке (например, <i>auth</i> или <i>profiles</i>).<br>
                4. Справа найдите раздел <b>Request Headers</b> (Заголовки запроса).<br>
                5. Найдите строку <b>Authorization</b>. Ваш токен — это весь длинный текст ПОСЛЕ слова <code>Bearer </code>.<br>
                <img src="/guide.png" onclick="openLightbox(this.src)" style="width:100%;border-radius:12px;margin:12px 0;border:1px solid var(--border);box-shadow:0 4px 16px rgba(0,0,0,0.4);cursor:zoom-in;" alt="Скриншот-гайд" title="Нажми, чтобы увеличить" onerror="this.style.display='none'">
            </div>
            <div class="step-block">
                <b>Автоматически:</b> нажмите на «Токен из браузера» в разделе Инструментарий ниже на этой странице, скрипт автоматически найдет ключ.
            </div>
        </div>
        <button class="primary" onclick="hideHelp()">Понятно, спасибо</button>
    </div>
</div>

<div id="keywordModal" class="modal-overlay" onclick="if(event.target===this) hideKeywordModal()">
    <div class="modal-box">
        <div class="modal-title">Ручной ввод ключевых слов</div>
        <div class="modal-text" style="margin-bottom:10px;">
            Вставь сюда ключевые слова или целые предложения через запятую. Длина не ограничена. Если оставить пустым — сгенерируются автоматически.
        </div>
        <textarea id="manualKeywords" placeholder="Например: Heath, Mironshafen, Mountain Day, Громкий звук, Кэрол..."></textarea>
        <div style="display:flex; gap:10px; margin-top:10px;">
            <button onclick="hideKeywordModal()">Отмена</button>
            <button class="primary" onclick="submitKeywords()">Поехали!</button>
        </div>
    </div>
</div>

<div id="lightbox" class="lightbox" onclick="this.style.display='none'">
    <img id="lightboxImg" src="">
</div>

<script>
function switchTab(tabId) {
    document.querySelectorAll('.tab-content').forEach(el => el.classList.remove('active'));
    document.querySelectorAll('.tab-btn').forEach(el => el.classList.remove('active'));
    document.getElementById('tab-' + tabId).classList.add('active');
    document.getElementById('btn-tab-' + tabId).classList.add('active');
}
function openLightbox(src){document.getElementById('lightboxImg').src=src;document.getElementById('lightbox').style.display='flex';}
function showHelp(){document.getElementById('helpModal').style.display='flex';}
function hideMobileHelp(){document.getElementById('mobileHelpModal').style.display='none';}
function showMobileHelp(){document.getElementById('mobileHelpModal').style.display='flex';}

function hideHelp(){document.getElementById('helpModal').style.display='none';}
function hideKeywordModal(){document.getElementById('keywordModal').style.display='none';}

function log(msg){ const l=document.getElementById('log'); const time=new Date().toLocaleTimeString('ru-RU',{hour12:false}); const line=document.createElement('div'); line.textContent='['+time+'] '+msg; line.style.marginBottom='4px'; l.appendChild(line); l.scrollTop=l.scrollHeight; }

let pendingExtract = { card: '', lore: '' };

function saveLLMConfig() {
    const endpoint = document.getElementById('llmEndpoint').value.trim();
    const apiKey = document.getElementById('llmApiKey').value.trim();
    const model = document.getElementById('llmModel').value.trim();
    log('>> Сохранение настроек API...');
    fetch('/api/action', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({type: 'save_llm', llm_config: {endpoint, api_key: apiKey, model}})
    }).then(res => res.json()).then(data => log(data.message)).catch(e => log('Сбой: ' + e));
}

function extractAll(cardMode, loreMode) {
    try {
        const botId = document.getElementById('botId').value.trim();
        if(!botId){ alert('Пожалуйста, вставь ссылку или ID бота!'); return; }
        const kwMethod = document.querySelector('input[name="kwMethod"]:checked').value;
        if (kwMethod === 'nlp' && loreMode === 'private') {
            pendingExtract = { card: cardMode, lore: loreMode };
            document.getElementById('manualKeywords').value = ''; 
            document.getElementById('keywordModal').style.display = 'flex';
        } else {
            doFetch(cardMode, loreMode, kwMethod, '');
        }
    } catch(e) { alert("JS Error in extractAll: " + e); }
}

function submitKeywords() {
    const manualKw = document.getElementById('manualKeywords').value.trim();
    hideKeywordModal();
    doFetch(pendingExtract.card, pendingExtract.lore, 'nlp', manualKw);
}

function doFetch(cardMode, loreMode, kwMethod, manualKw) {
    const botId = document.getElementById('botId').value.trim();
    const uToken = document.getElementById('userToken').value.trim();
    const ep = document.getElementById('llmEndpoint').value.trim();
    const ak = document.getElementById('llmApiKey').value.trim();
    const ml = document.getElementById('llmModel').value.trim();
    log(`>> Запуск: Карточка [${cardMode}] + Лор [${loreMode}]...`);
    fetch('/api/extract', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ id: botId, token: uToken, card_mode: cardMode, lore_mode: loreMode, keyword_method: kwMethod, manual_keywords: manualKw, llm_config: {endpoint: ep, api_key: ak, model: ml} })
    }).then(res => res.json()).then(data => log(data.message)).catch(e => log('Сбой: ' + e));
}

function saveToken(){
  let uToken = document.getElementById('userToken').value.trim();
  if(!uToken && document.getElementById('userTokenNew')) uToken = document.getElementById('userTokenNew').value.trim();
  if(!uToken){ log('Ошибка: Поле токена пустое.'); logNew('Ошибка: Поле токена пустое.<br>'); return; }
  log('>> Сохранение...'); logNew('>> Сохранение...<br>');
  fetch('/api/action',{ method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({type:'save_token',token:uToken})
  }).then(res=>res.json()).then(data=>{ log(data.message); logNew(data.message + '<br>'); }).catch(e=>{ log('Сбой: '+e); logNew('Сбой: '+e+'<br>'); });
}

function grabToken(){
  try{
    log('>> Автопоиск токена...'); logNew('>> Автопоиск токена...<br>');
    fetch('/api/action',{ method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({type:'grab_token'})
    }).then(res=>res.json()).then(data=>{
        log(data.message); logNew(data.message + '<br>');
        if(data.token){
            if(document.getElementById('userToken')) document.getElementById('userToken').value = data.token;
            if(document.getElementById('userTokenNew')) document.getElementById('userTokenNew').value = data.token;
        }
    }).catch(e=>{ log('Сбой: '+e); logNew('Сбой: '+e+'<br>'); });
  }catch(e){alert("JS Error in grabToken: "+e);}
}

function extractChatLore() {
    const botId = document.getElementById('botId').value.trim();
    const uToken = document.getElementById('userToken').value.trim();
    if(!botId){ alert('Вставь ссылку на ЧАТ! (вида .../chats/1234567)'); return; }
    log(`>> Запуск извлечения лора из чата...`);
    fetch('/api/extract_chat_lore', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ id: botId, token: uToken })
    }).then(res => res.json()).then(data => log(data.message)).catch(e => log('Сбой: ' + e));
}
</script>
</body>
</html>"""

@app.route('/')
def index():
    config = {"endpoint": "https://api.openai.com/v1", "api_key": "", "model": "gpt-4o-mini"}
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                saved = json.load(f)
                config.update(saved)
        except: pass
    return render_template_string(HTML, endpoint=config['endpoint'], api_key=config['api_key'], model=config['model'])

@app.route('/guide.png')
def guide_img():
    return send_from_directory(os.path.dirname(os.path.abspath(__file__)), 'guide.png')

@app.route('/static/manifest.json')
def manifest():
    return send_from_directory(os.path.join(app.root_path, 'static'), 'manifest.json')

@app.route('/api/extract', methods=['POST'])
def do_extract():
    try:
        req = request.json
        bot_input = req.get('id', '')
        user_token = req.get('token', '')

        # --- НОВОЕ: Проверка, если вставлена ссылка на скрипт/лорбук ---
        script_match = re.search(r'/scripts/([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})', bot_input)
        if script_match:
            script_id = script_match.group(1)
            from core.extractor import extract_script_direct
            res = extract_script_direct(script_id, os.path.dirname(os.path.abspath(__file__)), custom_token=user_token)
            return jsonify({"status": "success", "message": res})
        # ------------------------------------------------------------

        card_mode = req.get('card_mode', 'public')
        lore_mode = req.get('lore_mode', 'public')
        kw_method = req.get('keyword_method', 'nlp')
        manual_kw = req.get('manual_keywords', '')
        llm_config = req.get('llm_config', {})

        m = re.search(r'([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}|\d{8,})', bot_input)
        if not m: return jsonify({"status": "error", "message": "Ошибка: Не найден ID бота или чата."})

        char_id = m.group(1)
        from core.extractor import extract_all
        res = extract_all(
            char_id, os.path.dirname(os.path.abspath(__file__)), custom_token=user_token,
            card_mode=card_mode, lore_mode=lore_mode, keyword_method=kw_method,
            manual_keywords=manual_kw, llm_config=llm_config
        )
        return jsonify({"status": "success", "message": res})
    except Exception as e:
        return jsonify({"status": "error", "message": f"Внутренняя ошибка: {str(e)}"})


@app.route('/api/extract_chat_lore', methods=['POST'])
def do_extract_chat_lore():
    try:
        req = request.json
        chat_input = req.get('id', '')
        user_token = req.get('token', '')
        
        m = re.search(r'(\d{8,})', chat_input)
        if not m: return jsonify({"status": "error", "message": "Не найден ID чата. (Убедись, что ссылка вида .../chats/1234567)"})
        
        chat_id = m.group(1)
        from core.extractor import extract_lore_from_existing_chat
        res = extract_lore_from_existing_chat(chat_id, os.path.dirname(os.path.abspath(__file__)), custom_token=user_token)
        return jsonify({"status": "success", "message": res})
    except Exception as e:
        return jsonify({"status": "error", "message": f"Ошибка: {str(e)}"})
    
@app.route('/api/action', methods=['POST'])
def do_action():
    try:
        req = request.json
        type_ = req.get('type')
        base = os.path.dirname(os.path.abspath(__file__))

        if type_ == 'save_llm':
            llm_config = req.get('llm_config', {})
            try:
                with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
                    json.dump(llm_config, f, ensure_ascii=False, indent=2)
                print(f"[*] Настройки API сохранены в {os.path.basename(CONFIG_FILE)}")
                return jsonify({"status": "success", "message": "Настройки API успешно сохранены в llm_config.json!"})
            except Exception as e:
                return jsonify({"status": "error", "message": f"Ошибка сохранения: {e}"})
                
        elif type_ == 'grab_token':
            from core.token_grabber import grab_token as _grab
            browser, tok = _grab()
            if tok:
                with open(os.path.join(base, 'janitor_token.txt'), 'w', encoding='utf-8') as f:
                    f.write(tok)
                return jsonify({"status": "success", "message": f"Токен найден в {browser} и сохранён!", "token": tok})
            return jsonify({"status": "error", "message": "Токен не найден: авторизации janitorai.com нет ни в одном браузере."})
        elif type_ == 'save_token':
            token_val = req.get('token', '').strip().strip('"').strip("'")
            if 'access_token' in token_val:
                m = re.search(r'\{[^{]*"access_token"[^}]*\}', token_val)
                if m:
                    try:
                        parsed = json.loads(m.group(0))
                        token_val = parsed.get('access_token', token_val)
                    except: pass
                elif token_val.startswith('base64-'):
                    try:
                        decoded = base64.b64decode(token_val[7:]).decode('utf-8')
                        parsed = json.loads(decoded)
                        token_val = parsed.get('access_token', token_val)
                    except: pass
            if token_val.startswith('Bearer '):
                token_val = token_val[7:].strip()
            if token_val:
                with open(os.path.join(base, 'janitor_token.txt'), 'w', encoding='utf-8') as f:
                    f.write(token_val)
                return jsonify({"status": "success", "message": "Токен расшифрован, очищен и сохранён."})
            return jsonify({"status": "error", "message": "Токен пуст."})
    except Exception as e:
        return jsonify({"status": "error", "message": f"Внутренняя ошибка: {str(e)}"})

def open_browser():
    try:
        webbrowser.open_new("http://127.0.0.1:5000")
    except Exception:
        pass # На телефоне просто молча пропускаем

if __name__ == '__main__':
    threading.Timer(1.5, open_browser).start()
    app.run(host='127.0.0.1', port=5000, debug=False)