/**
 * 投稿の起動役（Google Apps Script に置いているものの控え）。
 *
 * GitHub の定期実行（cron）は5〜14時間遅れたり実行されなかったりするため、
 * Apps Script の時間主導トリガーで毎回20時半ごろに post-reel ワークフローを起動する。
 * scheduled=true を渡すので、投稿日以外・今日すでに投稿済みなら GitHub 側で何もしない。
 *
 * 鍵: スクリプト プロパティ GH_TOKEN（GitHub の fine-grained token
 *     「movie-reels-dispatch」。対象は movie-reels のみ、権限は Actions の読み書きだけ）
 * 初回: setup() を1回実行するとトリガーが作られる（作り直しも同じ）。
 */
const REPO = 'shion-yoshino/movie-reels';
const WORKFLOW = 'post-reel.yml';

function postWeekday() { dispatch_('weekday'); }
function postSaturday() { dispatch_('saturday'); }

function dispatch_(mode) {
  const res = UrlFetchApp.fetch(
    'https://api.github.com/repos/' + REPO + '/actions/workflows/' + WORKFLOW + '/dispatches',
    {
      method: 'post',
      contentType: 'application/json',
      headers: headers_(),
      payload: JSON.stringify({ ref: 'main', inputs: { mode: mode, scheduled: 'true' } }),
      muteHttpExceptions: true,
    });
  const code = res.getResponseCode();
  console.log(mode + ' -> HTTP ' + code + ' ' + res.getContentText());
  // 失敗すると Google から失敗通知のメールが届く
  if (code !== 204) throw new Error('GitHub への投稿開始の指示に失敗しました: HTTP ' + code);
}

function setup() {
  ScriptApp.getProjectTriggers().forEach(function (t) { ScriptApp.deleteTrigger(t); });
  [ScriptApp.WeekDay.MONDAY, ScriptApp.WeekDay.WEDNESDAY, ScriptApp.WeekDay.FRIDAY].forEach(function (d) {
    ScriptApp.newTrigger('postWeekday').timeBased().onWeekDay(d)
      .atHour(20).nearMinute(30).inTimezone('Asia/Tokyo').create();
  });
  ScriptApp.newTrigger('postSaturday').timeBased().onWeekDay(ScriptApp.WeekDay.SATURDAY)
    .atHour(20).nearMinute(30).inTimezone('Asia/Tokyo').create();
  checkToken();
  console.log('トリガーを設定しました: ' + ScriptApp.getProjectTriggers().length + ' 件');
}

/** 投稿はせず、鍵でワークフローを読めるかだけ確かめる。 */
function checkToken() {
  const res = UrlFetchApp.fetch(
    'https://api.github.com/repos/' + REPO + '/actions/workflows/' + WORKFLOW,
    { headers: headers_(), muteHttpExceptions: true });
  console.log('鍵の確認 -> HTTP ' + res.getResponseCode());
  if (res.getResponseCode() !== 200) throw new Error('鍵が使えません: HTTP ' + res.getResponseCode());
}

function headers_() {
  const token = PropertiesService.getScriptProperties().getProperty('GH_TOKEN');
  if (!token) throw new Error('スクリプト プロパティ GH_TOKEN が未設定です');
  return {
    Authorization: 'Bearer ' + token,
    Accept: 'application/vnd.github+json',
    'X-GitHub-Api-Version': '2022-11-28',
  };
}
