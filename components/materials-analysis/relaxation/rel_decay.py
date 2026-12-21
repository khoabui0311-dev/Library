# VitriFit © 2025 Vo Khoa Bui. Academic and Research License. See LICENSE and SOURCE.json.
import numpy as np
from rel_ids import PRONY

def prony_log_decay(t, fraction, tau_fast, tau_slow):
    with np.errstate(divide='ignore'):
        return np.logaddexp(np.log(fraction) - t/tau_fast,
                            np.log1p(-fraction) - t/tau_slow)

def conditional_relaxation(name, t, params, reference_time):
    """Predict G(t)/G(reference_time) in log space without resetting physical time."""
    t = np.asarray(t, dtype=float)
    def log_decay(x):
        if name == PRONY:
            return prony_log_decay(x, *params)
        if name == 'Maxwell':
            return -x / params[0]
        if name == 'Single_KWW':
            return -(x / params[0]) ** params[1]
        if name == 'Dual_KWW':
            A, tau1, beta1, tau2, beta2 = params
            with np.errstate(divide='ignore'):
                return np.logaddexp(np.log(A) - (x/tau1)**beta1,
                                    np.log1p(-A) - (x/tau2)**beta2)
        raise ValueError('Unknown relaxation model')
    return np.exp(log_decay(t) - log_decay(np.asarray(reference_time)))
