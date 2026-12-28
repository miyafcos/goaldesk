/// 待たせる処理を別のスレッドで動かし、落ちたときも、いつもの失敗と同じに返す
pub async fn run_blocking<T, F>(label: &'static str, task: F) -> Result<T, String>
where
    T: Send + 'static,
    F: FnOnce() -> Result<T, String> + Send + 'static,
{
    tauri::async_runtime::spawn_blocking(task).await.map_err(|error| format!("join {label}: {error}"))?
}
