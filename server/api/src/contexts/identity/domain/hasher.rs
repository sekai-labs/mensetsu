use crate::shared::error::{AppError, Result};
use argon2::{
    password_hash::{
        rand_core::OsRng, PasswordHash, PasswordHasher as _, PasswordVerifier as _, SaltString,
    },
    Argon2,
};

pub trait PasswordHasher: Send + Sync {
    /// Hashes a plaintext password with a fresh random salt for storage.
    ///
    /// # Arguments
    /// * `password` - Raw password supplied by the user.
    ///
    /// # Returns
    /// A self-describing hash string (algorithm, parameters, salt, digest).
    ///
    /// # Errors
    /// Returns an external-service error if the hashing backend fails.
    fn hash_password(&self, password: &str) -> Result<String>;
    /// Checks a plaintext password against a previously stored hash.
    ///
    /// # Arguments
    /// * `password` - Raw password supplied by the user.
    /// * `hash` - Stored encoded password hash.
    ///
    /// # Returns
    /// `true` if the password matches, `false` otherwise. A malformed stored
    /// hash yields `Ok(false)` rather than an error.
    ///
    /// # Errors
    /// Reserved for unexpected hashing-backend failures.
    fn verify_password(&self, password: &str, hash: &str) -> Result<bool>;
}

#[derive(Clone, Default)]
pub struct Argon2PasswordHasher;

impl Argon2PasswordHasher {
    /// Creates a stateless Argon2id hasher using default parameters.
    ///
    /// # Returns
    /// A zero-sized hasher value; all state lives in Argon2 defaults.
    pub fn new() -> Self {
        Self
    }
}

impl PasswordHasher for Argon2PasswordHasher {
    /// Hashes a password with Argon2 and a cryptographically random salt.
    ///
    /// # Arguments
    /// * `password` - Plaintext password to hash.
    ///
    /// # Returns
    /// The PHC-encoded Argon2 hash string.
    ///
    /// # Errors
    /// Returns [`AppError::ExternalService`] if hashing fails.
    fn hash_password(&self, password: &str) -> Result<String> {
        let salt = SaltString::generate(&mut OsRng);
        let argon2 = Argon2::default();
        let password_hash = argon2
            .hash_password(password.as_bytes(), &salt)
            .map_err(|e| AppError::ExternalService(format!("Password hashing failed: {e}")))?
            .to_string();
        Ok(password_hash)
    }

    /// Verifies a password against a stored Argon2 hash in constant time as
    /// provided by the argon2 crate.
    ///
    /// # Arguments
    /// * `password` - Plaintext password to check.
    /// * `hash` - PHC-encoded hash previously produced by this hasher.
    ///
    /// # Returns
    /// `true` on match; `false` when the hash is malformed or does not match.
    ///
    /// # Errors
    /// Currently never errors, but the `Result` is kept for trait symmetry.
    fn verify_password(&self, password: &str, hash: &str) -> Result<bool> {
        let parsed_hash = match PasswordHash::new(hash) {
            Ok(h) => h,
            Err(_) => return Ok(false),
        };
        let argon2 = Argon2::default();
        Ok(argon2
            .verify_password(password.as_bytes(), &parsed_hash)
            .is_ok())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    /// Round-trips hashing and verification, asserting the correct password
    /// verifies and a wrong one does not.
    fn test_hash_and_verify_password() {
        let hasher = Argon2PasswordHasher::new();
        let password = "SuperSecretPassword123!";
        let hash = hasher
            .hash_password(password)
            .expect("Hashing should succeed");
        assert!(hasher.verify_password(password, &hash).unwrap());
        assert!(!hasher.verify_password("WrongPassword!", &hash).unwrap());
    }
}
