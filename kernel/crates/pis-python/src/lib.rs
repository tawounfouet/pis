mod conversions;
mod strict;

use pyo3::exceptions::{PyRuntimeError, PyTypeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyBytesMethods};
use serde_json::{json, Value};

const MATCH: &str = "pik.match_day.v1";
const COMPARE: &str = "pik.compare_assertions.v1";
const ACCESS: &str = "pik.access.v1";
const PLAN: &str = "pik.correction.v1";

fn encode(py: Python<'_>, value: Value) -> PyResult<Bound<'_, PyBytes>> {
    let buf = serde_json::to_vec(&value).map_err(|_| PyRuntimeError::new_err("PIK_OUTPUT"))?;
    if buf.len() > strict::MAX {
        return Err(PyRuntimeError::new_err("PIK_OUTPUT"));
    }
    PyBytes::new_with(py, buf.len(), |dst| {
        dst.copy_from_slice(&buf);
        Ok(())
    })
}

type Compute = fn(&Value) -> Result<Value, &'static str>;

fn call<'py>(
    raw: &Bound<'py, PyAny>,
    expected: &'static str,
    compute: Compute,
) -> PyResult<Bound<'py, PyBytes>> {
    let data = raw
        .cast_exact::<PyBytes>()
        .map_err(|_| PyTypeError::new_err("EXPECTED_BYTES"))?;
    let dto =
        strict::decode(data.as_bytes()).ok_or_else(|| PyValueError::new_err("INVALID_INPUT"))?;
    if dto["contract"].as_str() != Some(expected) {
        return Err(PyValueError::new_err("UNSUPPORTED_CONTRACT"));
    }
    let output = compute(&dto).map_err(PyValueError::new_err)?;
    encode(raw.py(), output)
}

#[pymodule(gil_used = true)]
mod pis_native {
    use super::*;

    #[pyfunction]
    fn contract_info(py: Python<'_>) -> PyResult<Bound<'_, PyBytes>> {
        encode(
            py,
            json!({
                "contract":"pik.bridge.v1", "package_version":env!("CARGO_PKG_VERSION"),
                "rules":"pik.rules.e1.1", "policy":"owner.lab.v1",
                "profile":"attestation.lab.v1", "max_bytes":strict::MAX, "max_depth":8,
                "operations":{"match_day":MATCH, "compare_assertions":COMPARE,
                              "authorize":ACCESS, "plan_correction":PLAN}
            }),
        )
    }

    #[pyfunction]
    fn match_day<'py>(raw: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyBytes>> {
        call(raw, MATCH, conversions::match_day)
    }

    #[pyfunction]
    fn compare_assertions<'py>(raw: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyBytes>> {
        call(raw, COMPARE, conversions::compare_assertions)
    }

    #[pyfunction]
    fn authorize<'py>(raw: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyBytes>> {
        call(raw, ACCESS, conversions::authorize)
    }

    #[pyfunction]
    fn plan_correction<'py>(raw: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyBytes>> {
        call(raw, PLAN, conversions::plan_correction)
    }
}
