use std::collections::HashMap;
use std::convert::TryFrom;
use std::fs::File;
use std::io::Read;
use std::path::{Path, PathBuf};
use std::sync::{Arc, RwLock};

type FontBytes = Arc<Vec<u8>>;

struct Entries {
    remaining: usize,
    files: HashMap<PathBuf, Option<FontBytes>>,
}

pub(super) struct FileCache(RwLock<Entries>);

impl std::fmt::Debug for FileCache {
    fn fmt(&self, fmt: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        fmt.debug_struct("FileCache").finish_non_exhaustive()
    }
}

impl FileCache {
    pub(super) fn new(max_bytes: usize) -> Self {
        Self(RwLock::new(Entries {
            remaining: max_bytes,
            files: HashMap::new(),
        }))
    }

    pub(super) fn get(&self, path: &Path) -> Option<FontBytes> {
        if let Some(cached) = self.0.read().ok()?.files.get(path) {
            return cached.clone();
        }

        let mut entries = self.0.write().ok()?;
        if let Some(cached) = entries.files.get(path) {
            return cached.clone();
        }

        let mut file = File::open(path).ok()?;
        let metadata = file.metadata().ok()?;
        let len = usize::try_from(metadata.len()).ok()?;
        if !metadata.is_file() || len == 0 || len > entries.remaining {
            entries.files.insert(path.to_path_buf(), None);
            return None;
        }
        let mut bytes = vec![0; len];
        file.read_exact(&mut bytes).ok()?;
        if file.read(&mut [0]).ok()? != 0 {
            return None;
        }
        let bytes = Arc::new(bytes);
        entries.remaining -= len;
        entries
            .files
            .insert(path.to_path_buf(), Some(bytes.clone()));
        Some(bytes)
    }
}
