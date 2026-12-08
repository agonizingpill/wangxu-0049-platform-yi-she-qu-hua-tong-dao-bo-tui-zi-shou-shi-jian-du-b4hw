"""Estimate two independent fader targets using shared standardized gesture inputs."""
import numpy as np
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

from domain.gesture_history import FIELDS


def predict(form,rows):
    x=np.array([[row[key] for key in FIELDS] for row in rows])
    y=np.array([[row["gain_db"],row["delay_ms"]] for row in rows])
    pre=StandardScaler().fit(x)
    features=pre.transform(x)
    model=Ridge(alpha=.65).fit(features,y)
    gain,delay=model.predict(pre.transform([[form[key] for key in FIELDS]]))[0]
    metrics={"rows":len(rows),"rmse":np.sqrt(np.mean((model.predict(features)-y)**2,axis=0)).tolist(),
             "coefficients":model.coef_.tolist()}
    return float(gain),max(0.,float(delay)),metrics
