//! accounts のコードは mycmux (Tauri のアプリ) から写した物で、tauri の名前をいくつか使う。その分だけを、ウィンドウなしで用意する。
//! 写したコードに手を入れずに済ませるための物なので、使われていない機能は足さない。

use std::any::{Any, TypeId};
use std::collections::HashMap;
use std::ops::Deref;
use std::path::PathBuf;
use std::sync::Arc;

pub mod async_runtime {
    use std::future::Future;
    use std::sync::OnceLock;

    pub use tokio::task::JoinHandle;

    fn runtime() -> &'static tokio::runtime::Runtime {
        static RUNTIME: OnceLock<tokio::runtime::Runtime> = OnceLock::new();
        RUNTIME.get_or_init(|| tokio::runtime::Builder::new_multi_thread().worker_threads(2).enable_all().build().expect("tokio runtime"))
    }

    pub fn spawn<F>(future: F) -> JoinHandle<F::Output>
    where
        F: Future + Send + 'static,
        F::Output: Send + 'static,
    {
        runtime().spawn(future)
    }

    pub fn spawn_blocking<F, R>(work: F) -> JoinHandle<R>
    where
        F: FnOnce() -> R + Send + 'static,
        R: Send + 'static,
    {
        runtime().spawn_blocking(work)
    }

    pub fn block_on<F: Future>(future: F) -> F::Output {
        runtime().block_on(future)
    }
}

type Shared = Arc<dyn Any + Send + Sync>;
type Listener = Box<dyn Fn(&str, serde_json::Value) + Send + Sync>;

/// 置き場・共有の状態・出来事の知らせ先をまとめた物
#[derive(Clone)]
pub struct AppHandle(Arc<Inner>);

struct Inner {
    data_dir: PathBuf,
    states: HashMap<TypeId, Shared>,
    listener: Listener,
}

pub struct Builder {
    data_dir: PathBuf,
    states: HashMap<TypeId, Shared>,
}

impl Builder {
    pub fn new(data_dir: PathBuf) -> Self {
        Self { data_dir, states: HashMap::new() }
    }

    pub fn manage<T: Send + Sync + 'static>(mut self, state: T) -> Self {
        self.states.insert(TypeId::of::<T>(), Arc::new(state));
        self
    }

    pub fn build(self, listener: impl Fn(&str, serde_json::Value) + Send + Sync + 'static) -> AppHandle {
        AppHandle(Arc::new(Inner { data_dir: self.data_dir, states: self.states, listener: Box::new(listener) }))
    }
}

pub struct State<'r, T>(Arc<T>, std::marker::PhantomData<&'r T>);

impl<T> Deref for State<'_, T> {
    type Target = T;
    fn deref(&self) -> &T {
        &self.0
    }
}

pub struct PathResolver(PathBuf);

impl PathResolver {
    pub fn app_data_dir(&self) -> Result<PathBuf, String> {
        Ok(self.0.clone())
    }
}

pub trait Manager {
    fn path(&self) -> PathResolver;
    fn try_state<T: Send + Sync + 'static>(&self) -> Option<State<'_, T>>;
    fn state<T: Send + Sync + 'static>(&self) -> State<'_, T> {
        self.try_state().expect("state() called before manage()")
    }
}

impl Manager for AppHandle {
    fn path(&self) -> PathResolver {
        PathResolver(self.0.data_dir.clone())
    }

    fn try_state<T: Send + Sync + 'static>(&self) -> Option<State<'_, T>> {
        let state = self.0.states.get(&TypeId::of::<T>())?.clone().downcast::<T>().ok()?;
        Some(State(state, std::marker::PhantomData))
    }
}

pub trait Emitter {
    fn emit<S: serde::Serialize>(&self, event: &str, payload: S) -> Result<(), serde_json::Error>;
}

impl Emitter for AppHandle {
    fn emit<S: serde::Serialize>(&self, event: &str, payload: S) -> Result<(), serde_json::Error> {
        (self.0.listener)(event, serde_json::to_value(payload)?);
        Ok(())
    }
}
