import assert from "node:assert/strict";
import test from "node:test";
import { gunzipSync } from "node:zlib";
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { buildComparisonSnapshot, buildRunEvidenceSnapshot } from "../src/comparison.js";
import {
  candidateModelParameters,
  validateCandidateSnapshot
} from "../src/candidateHealth.js";
import { ComparisonReadError, readRunSnapshot } from "../src/comparisonApi.js";
import { createComparisonLoader } from "../src/comparisonLoader.js";
import {
  commitTimeBasisEvidence,
  commitTimeBasisSourceEvidence,
  resolveSnapshotCommitTimeBasis
} from "../src/commitTimeBasis.js";
import { runFromAnalysisItem } from "../src/workspace.js";

// These gzip/base64 documents were generated only from the candidate Python test helpers,
// with synthetic v1 metrics; none is a curated workspace result.
const COMPLETE_FIXTURE = "H4sIAAAAAAACCu1aW28bxxX+KwKfElRmZnd29qL3As1bEAR9qCEQszOz1jbkkt0lZQcGAdWpbaW2I7exrTQSnAh1GjWIL4kNX2S7eeg/abSU9OS/0DMzy73wYtmlBBSGDUEWz87OOeebcx+erSVsSbTob0WchO2otmDM12LRaSdhtx1/8j4XUTfsflJbiHrNpn5SW6iJM7TVaYr3OnH794J1a/CgF73P4Qn8f4LRiIecdgXQky6Nux+IOGzLpyYy7RPIALqI+ARq0mu1aAzczmZSNZZHxJrIPGn3YiYawLsRThLilIhEDH/yBu3m/CTLjxBaUD+/k6tiCkrSWKlba7Wj7hJQO0rKhtKjkHX03WwVaJWvMaesYe1e1FX6dNtd2kxA2T6oENFOstTuStUZsI5DvwcHMFzted58QQdAGupl9cDrDxGYitsfeiKR6p8OI94+rZa9XB9QpCHOsGYvCZfFNJX6cmvNOdFyt1phN/uz2YSzURIoZt0e0OF8GaxNJBj0lChBEYguyA3gofnaaTiBrojU38nHYaej6MAMDly+HUanpmwaRp1etxEL1o55MrZXGC3TZqh58F6nGTIwiWSETb4MtqFJO1LH0wfmYZL0xBuqWwd8u5FZyRuqYsmn3lANY9EEwptpokrBloATZEq//zkThF3Rgh1OHm1+6YxnsqNLGzqq5oeFslDUaHcgq+XphAzJrNlOCjKSxzay1FK06jqsaC0RnypoZkFryOwJu9Vt23bmaxRMa1naz1iesnI7LFlXRTDeg71kAksUyiUBKstagoc0anD6CRwXqaOyfNO3KNZU3jdQHfUXVRSA8wbTlzZ0JCd/jKk1d7AAonNuK9p4Jxic5t8YfWv08xJNGrkjdeOekDpknnZysb84PaWP7nRIjDk8YPSrrMsp9vh5jaW842c5moKOn2M5JRw3N/jYDMFWlGcOBVgStAlVdNY86E+/PtNp0ohqzvoBg4jvqwL9N5UXCvrElzI3HL5z/D2DgU4Y7kfIWrCsBdOTztxqc9GUrCPaks6c73BiWfUzkApl8IxkyDkJUWjeQPB7UUX1TjuC5qpxWoSnlrQNqriq2g9Ut/QRUb8dZ2qjOibKPeFFGTsieQpANUl/Pn+1waCPKDz3sLRhTEoQkjgaxfuToz7tqNSTR2QgZDEXS21rTbEsmo3uEki91G5yJZk2A1DSVUvAsPwmwGOrT6dpHCmLs2TMhh4plvEy3yDLBTnMDYlwZqHlY2e9WAVXLRZtnqARW2rHDtHn0gqHySNReQM+h61eKzsLlejAXMNEtsAN1QnKdapUPr52UBkLb4zRVc6CaKWeA05e3cQFVSEs3VLDCJDLsqo7sjojTsgbCmAJHw/jYTyo9aKPo/bpKLdgtqRNWHteELdbE7dqj1P7hyauo0N0ROVRYHKXG/E1264b495mu3Ubj7ubQwqzhM198JFmGIkpSPE4lFYpoyEk/uWQi4iNFR+6bE7CUxDfelKBmoVNYQSUWSJgBnYtA3kWYa7lC+qyAFOfUOozzxCGETCbYQ8xC1HHRZZBhMvslyh7NkdJa02XadjUDliuBoYKlKUKSGAzQQ2XAzvPtiziGj5xRRA4nsVcjyDCfS4EYQR5jg/CAR2k53YADxxU64+BXEij0X4NaRgXDLa2OUOmYZqEOS41fdsXpuEK27OZ7bjY4y4xXRObviU8TLBpMEyJIXwaZNOLyuHm4jgqyryGNIRzgMWxkAumiYXh+yY1qM0pMXngMAcT27YMGjiW5yPLNDzHQ8gVAsGKAJ7UZGxJen7Wn4yGbzAY2uwJHZorMlZLYC3Ya8jNBeUuBUiw51Pf8R2PYscwPGYKy3EDaVcmnDDhHmYGCZjpwWcHjFFYwoFcVutPziu5wKRwS3QE8jqUW67jcht5vk8tJDAniGOXwQkj23WwZyOTCRdjRFywOSzgASOO6RPmI8p0XTNNWCsXllh1QmZH1yQedm2DmODLRHCDB2ASHkUGCwjYokdM7ArHCgKXeD7zqWcShzoeOJYZGIGo9ccScWEJR2sIEkKH+b4TeBYcP9glBBQmsC+w6Qlq2mDYAhwHuY6DOZivbxrYMMGMsSc8xmv9l7WFExB2UJ14M4ttO8KEw/VtMF+bUcNENnWwz7DjQBQyTeRjbCMW2IFveIFHiI/tgDk2dohwPNfP7KHc5Oayqm638m++FDxlHzzWf75OxIB4TREDOSBACNfwMFira9rCtKgt7AA7nHAZVJHtANVlrmCcCp9TbssgW3jepI658L96ETFcXMd4Nqm5FMtgJsRS28Y+4hYhViBMHDiQlsB8PdOHKIsCy2TY9Sm2zID7GAzfYAS8toz3NJENVJL5KJAOOMGQBnzBGfUATgdCWOCDAxICLsgt3wDcLTAH0xEG55BCA0YEckwk4XdVbM755TWiIaVUU3hdazWK9idveLIKEqqEUGlYlEKLpZJdvT5GHGqQPdBY5YVFGAQi1tXE8GZG6w/lRNILgpCFsrnIJNCpt9WhcQiLhvLoF4f1Vwkx36YYPMSzOTY8l3HAwxIyx3IshOeYHmQw4XvUcz0XE2pKO0bEtIjjCMh4GBBbVP3jcpio8nt4SEWDNVID5d1luQUbtn9q1DNc0NPzQdmZqTlmDI1XV8QV+R1bQOgyTM59X0BW8JHMBNgQtuGgwAts3yE0cOXZc+4Yru0a3AhM1wIrsIjv1d7eqLy9UXl7o/L2RuUNv1HJg21lvDbD9Uo5RqrRmF42MhUDywnCU/kQPwu0NdGCDM11WB9PHdXhYmXLucGXdweb36d3Lg9Wr+5tfp3euZlevLC3dWew8t3u48/TJ/fTtXuDb7Yk8as/pSt/O1j5bLC9ld689MvKOeC2f2drcP3eYOOnvZ2f07Vz+yufHlxcgz3TR9/ubV86uPbV3rknL55d3n18Zffp3/e3tgeXvk6vrh58uZquPBus3tAcB9dXBzc39YbpF1fSnWvp6oXB2tr+z/fSze2DixcPNhT31Y306c5g/eHB+oP9y5+mGw/SC+f3vzuX3v06Xb33y8ofB5c/S8/fP1i//eLZGnBJnzwcbK6mz/+a/nhTvq503F9Zhx3KIh3848bghy3NV28uJYEkHEmE9YysmPufPFv7WMgvOUy4MpKzIl8NTt6XD+e0MICPvO1oy3qrtvv0/O7zzfTH63u3drQQexsPBp9/C9hJuFcvHGw92b8Lql6QQvTnh9xGb50KVh98OJHP883dxzsahL3PLw6+eTTY/EGievfKi2cbwHb/4X1NzM5i/aEk3tlKz3+bXlmTMk4QoXLJVRVBw/0qIqS3r1Y3foU7rinIwmld/1lvXGG9d217dwfQvDW4cbswKK3u+vbgu41pmh3GvdB0NtaLh472DinSVXQrm2Nl6FEIPFi7urtzS0vYi0JZZIGxvwd+IUNOMRhR0+isGu4pRQyE5v69PoflL7Vw7r25d/QoeO5XJfK7tflDRj+T+tRjHKvIzfMC30CjdlaZX5SAunEPgsucNq8KXruPv6/iRY4ILj3VmRGumac6U+EanfWMYQXO8HKgrCMCKpsozWpYs06UpiJVnTMVOH2o6XOHuN//k/fNPMuqglRgNHXAVTKrB0/3H326/2Br7/Kd/ZXzVdva2Tke28pmaTPCNvMsrQIbGU9NesA2IRFBZi3Z1t1ru/+6NPcO+s/KF8a7BViTxnHj6OkcCJDpVCzRAkChXMjT3P7F++m9v8zh2uiM6RD48DFP8yZWEuUJWQFc+ugnXTxkoX738e3d51d0Oi+ATG/9sxTv68MEqS9mh3DRM++g+Tlj7sSc5AG4YfTuK4GWDRNnAe0Ihonj1c90xJSpyYD/CnDpGeRR4nUURjbzIHOxejF4shLY5P1gJZClf96uyK9vSXXvJkdf+WU50EUQCB0dK+TyV5ZrC6Zdt4g9BkJxjNXrwdLxqWq+JIy+LpwojPySxCRpJH1EHKuOTEReIs/IBWFJIFUVj+atifKYU+Qxx+Qx3LozQZrF0ZvtyvfAk15LPzBt+e0QMCMue73ygBgMGCnts7tpqNVjsRy2e0l+X58Zm5pjQ9vepXlYzTcsU7UWDVA0TLQoctYQ0GYiRixssd+Hn/8CMKGtomUwAAA=";
const LOW_SAMPLE_FIXTURE = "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";
const UNKNOWN_FIXTURE = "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";

const MULTI_MONTH_FIXTURE = "H4sIAAAAAAACCu1dW4/cRnb+K4N+spFRu4rFqmLpPUD8tlgs8hBBaBTJoobZvqUvIxvCABM7kmZjyXKytrVZCfYKsWNlsZa0a8GWZTt+yD/JTveMnvwXcorFW3eTM6MZttRu0ZAlTbFYdW516vsOydKVxtDbUh3592owDHvdxnm82Riofm8YjnqDt9/0VXcUjt5unO+O221zpXG+od6SnX5bvdEf9P5ReaMGXBh33/ThCvx5zpNdP/TlSEH7cCQHo1+oQdjTVy1ksXMIQ7vq+nOtVPcedzpyALNdiaVqbc+JVTj5sDceeKoFc7fCIiEuqa4awF/9lhyl82lBfoXQ+ejXP+heAwlKykGkbqPT6462oLUfSdmK9Mg0mL837gValY8f9/F64y6MRDcbo95Itoeg7A6o0JX94VZvpFX3YOpB6I7BAUlvIcRm1g4GaUU3RxfETmKBUrv901gNtfqXw67fuxx1O1ofUKSl3vLa42G4rcpU2tFDm5mHRu5OJxzFf223wTeRBNFkozG0g3896DvUxpCXVKIciBioEcgNxkObjcvggZHqRn8f/jrs96N2mAwcru8Ou5dKBg27/fGoNVBeb+APF8YKu9uyHZo5/HG/HXoQEsO5adJuMIwc9rqRe3Zg8nA4HKs11a0Pa7sVR8maqphbU2uq4UC1oWE9QzRSsKPAg16k36l3gnCkOjDChWr3l/7i/nbqbcOa72OyauosFKeiVq8Pu1q6nfCk2Wv3hlkz0m6b60qjtqJ+HTW4VNjW0rtnggEkBNa2jp6FXYqkUZiLrRmx/DGMpLevYWTj3FQz3TrKD2W35cu3h8msmXjlY2R9FgbY2Vyqy60yl1sncDk5xuW42OXOyV3OluZy+5V1OSlzOTmBy+1jXG4Vu1yc3OV8aS6nr6zL7TKX2ydwOT3G5aTY5Rid3OfO0nzOXlmf0zKf09NwwDmf2yU+xyf3uViaz/kK+/xiBOnB34BjNSCsxPNL5MkpWg5A+jRWDBItQI9m/tb8XfM/b8lhK0XFo8FYaR1i2Hzhol4YBTBlWWOTJY5tL3FsWtnYF2frIeD2dgirPQrvePbGlpLt0VayDMxPf/tWvy270tA1c8EDDuRGJau/m7khay+8KY7l5J7lV9EwOoedXyH7vE3OY6FXRKfnq7aeuis7ekWkI5zb1pE9BHKoE1BXr9sLqIk2MYLfL0apsd/rqu6odVmFl7ZMISLKTlFBDjXtzYjXSrc3iNVGTRKBkSHcqBdgV/NQaLXozmZ6a8uT/Vx56jgihYuSrG6cz4U7xblT9iOElKY1aIgTF9HaNtpqW7Vboy2QeqvX9iPJTBiAkk7UBcLObYN5WPTTZTnoRpzbhh9h0tFAJ510AJhN90rN3NIWjjl63u3eeBBlKCOWbJ+TXW+rN+DU+KUTJhl4GPE4+DnsjDuxL7RRAQJshUNdFG5FtVHdLyoeLa9AGgWL31pojxJ/ux2pCjpx0rR51hpZWBcmjBnB5LrQMEp7O03bShsLkkFkYG0+PxwkRZTGuJ8Gr7dlohfjJgHEFQx6nVZBDh/1FgffOTbzV1c3iNVlvInsOOzyRkmX29w6Y6JpL640ZjctsbjUDP5KLNZwYX20w65aMJXJT/4g1BGpMyHsnNuhr7rewu5tikjD8BLktrFWoOG4RHDbx9LiUghOmUCYesKXrnKwCoTFCOKKCdshEnGXQC/CiMekR5UkVByh7JXUSkZruS3Dtll8+fSeKJCXKqAB85TEjo88WzDbpg52qaOCgAvbcwRF1Hd9pahHkeCuwhjaiWP7LIALHDV2FoycSWOs/RzScIUcDnNTN1C+73tYISFcS2DhB4wzx7MVc0A6LKgQIAWVyiEuothi3GbEiWv5M85NxYmBYiZNINvDnDhZsjObY6sTmjLhrIwWxQyhgCBBPccLXImYazNb0UA53LJszyI+8wll3KcOdRVXlu0HtqRUOTYKrIbONsOxG9fw5hM6hJFsj5VJ1slaj3LjLLJc0OY42/pK+o6UFBPhSpe7XEjCMRaepWzuBOB+ZIHfqS+Ih2ngWQJ+5jb1lK047G6NneKdJhWY5xcrt88sMJe+7XDHZ0i4rrSRIj5FPnE8y7URczgRDFkeBABB1IFQJAoueJRbLvVcJL0oTQ3KpKWZtKgK61oUApJhaknPpsrHELC+FBJhL6AW9gS1iKO4HQQOFa7nSmFRLrmA5WYFOFCNnYWtOYuEagNBW5B7rssDYYP7kS+R5J4iriKWUNJiDrIUVi4sRU58wWEBYoItLhARSnh+Y+coupVKTTbn8sAZxWawkMC3LoPwZZ7EFmKSE9cjnENusizkEsKQF7DAxSIQlLqEBR5nhFPFhePG4ZCnjqmsJgLyaWKBxh2RN8LucBwEoRdq1Jegj7nwCISDbPhfBcQTTOg1qAOAKu0CD7uQ7amASCHCEwiUsxyKQSkGu6Lvq9ziKyKjqR6x7KdV5GQJUAaBsmAfsBw7wK5LPAWpzQehHcgwsG0x38U+FdhWtgvZBFKNINxltifAX0xYeUe8XEVgFQSwyxIQ21d2QAj2pMKUSpcym8E2FASYMswVEQg2Pd9zINRcjzLXCwJpR5k8lSKHMXnyVNyAtVbGn1LGFENQgBphpHeGpy7mMH90+0JjokJ8wVgwRSchuGdgIEnyskNRnMYSmP2705eDEDol8sTVjRjE5U0muQW+dcBI4H/Y+TBWhFkcsrB0SOBTGxOHY0u6IAW3KOIB5QoCGLAFcwTXJruy3KcOSarETcyeAzBCf8YWsAxHTXo8YEwHn4WLdlMXwDO4eCWbXDPKmZlg5vgu1iSb85h9Z+WQZmyuFUGasZtqpHk6pJkDGKwK5LZ0qOlsznl+paEmqxgJ1VhzXmq74niosWaNNWus+WKwZmH9cLbqV2WRb7lwacZgeVHPDn8W9Dw7hlk0UjWYo4A4uL5LsRQB7LREWLAjBYRx4SmwveVJsHVgQd4iASiMMGABn8E25sESVo7DBfMKiUO1764kOwjAdvE8xIE0bbFIHKLd83S8gTQRWekyc6zyqoD/yNQ19j8d9reywHeaFlt97C8yga2m4CuO/asuitfYv7yQX4nUNfSvoX8N/V8S9LcW6rdVlmtr6P9SoD/DSPFAgkDck1RwPYmwAfNz33cc27KwL6TvSRdMAeb2XddnjgxgXYM/YI8ohP7VvsOcVT8pfR7oDxsOXQxCg6NOh/2tJmGrjf2NzquC/Y2ta/B/OvCfPaPnooq66dLBf9UvxSwX/Ff9mKIG/+WPVqphrzX6r9H/q4D+c6X2DHknRdVCamBq7QZ2R/W/Uq5QBd5dhSFynCdmG3nSQ5pEzGaSk1EcslBprrCwXDOcl8JwqC9trsVDFmYcS8Z5AKo7yEWwE9uSuETqjRlQBmx5jvB9W9rAdRBGjnZNIcOp9ou9ua8GTsxwWJPwBec4kH34aRkObjp8tRmO0XlFGE5s65rhnI7hZG+GxIZceYZT9ctYy6U4VT+NqSlO+ROkaiK4pjg1xXmFKE6e2GymxeNCipMjN5tRmfOVojiGbeQpjtV0nNNQHHuhol5lAb3mOC/nBS4L0g8ioKjwSKBsnyNfYNinHQ8sChnYlwH3sGOLQKMMUMILJKQEJihTjgMbs/6IoT/obYfD6MvtZKfKvs2fQ//psQX5r/eTkwOiozaSDmNz2Jr+qD86FG4gIV+pwYz8nCnYmzHsAq6rH0W5SEMdghXkJRSIgLmcygDc6Nu+z7HDHOzjAHIzswG+uaJRH09ZH09ZH09ZH0+55sdTpsl25mSWM5xVmc+R0akqptvcgSoQOUF4KT1EKU60DdVxYWc0aX1x65g9l2ZmyI3p7x5O7/5x8uDGdO+Dg7ufTh58Mrl+7eDeg+nuF/tP3p98+9Xk1qPpH+7pxt//y2T3P57t/mZ6/97kk/f+uvsOzHb44N70o0fTO385ePrj5NY7h7vvPrt+C8acfPP5wf33nn34+4N3vv3p+xv7T27uf/efh/fuT9/7dPLB3rPf7U12v5/ufWxmnH60N/3krhlw8tubk6cfTvauTW/dOvzx0eTu/WfXrz+7E82+d2fy3dPp7a+f3X58eOPdyZ3Hk2tXD794Z/Lw08neo7/u/vP0xm8mV796dvvLn76/BbNMvv16endv8sO/T/78ib490vFw9zaMkBfp2X99PP3TPTOvGVxLAptwV1vYHK+SnQN04Urj10rjnIITu/QxI25UMHxTX9wwwoB9NADpaeLQ2P/u6v4Pdyd//ujgs6dGiIM7j6fvfw620+beu/bs3reHD0HVa1oIXe40s80f+pVN9YtfFs7zw939J0+NEQ7evz79wzfTu3/SVn1486fv78C0h19/ZRpjX9z+Wjc+uDe5+vnk5i0tY4EIM2eMzYpgzH0SESZffjA78AkOGSuxLHjrox/NwDNTH3x4f/8pWPOz6cdfZgFl1L19f/rFnTLNjps90/RsU1889mSYYyoVUXbLh+NMYS8TeHrrg/2nnxkJx91QgywI9jdgXeiUk70sEB1kFL+gNo4UwQht/O/tDaJ/izpuvLHxmjlFaONvcs2vNzaPecO8qBCzxMqhHjzlZhjNx9lMgS5nqI8fQXLZMOE1Y6/9J3+ctRevyFzxm85ntNeZ65al9pqvZi4YC1bD0ZaiVVkKVRFYZy2ZlhpqtpCamemXpn3jmOW3SqvvzMXaWSNlNiqt4Oai6vF3h9+8e/j43sGNB4e7V2dD6+nTWauRqkKr5PCl5zPbmYvFM2aji1uTqSAXbESws+Zi6+GH+//z3sZr6P92f4tfz4yFmoUp3mx6YCOz92rzgAUBH6T72uH1ryaP/m0j9zC+7MHWQrn0BZerC8FEvtib2W7yzV8Mfoiz/f6TL/d/uGl29MyWk8/+OzNgcuJiPznXL7GgfOs1tLmBN85t6EnAlAS9viQ7vrBq+SIsKrdjFIN6I1gvI565Un9xtph7YSYN6kLpTNqb/Ov9XEZKvtY1TE8XytJKP7QrcLDJpVkzJfq/2X8yBozMm4jYjC0+Fs98PH+6SurbiAMspMlCofSpnEVSwdTR5HNSgeuRdYRIc6XanEwRnJ73fqFIVqFI6Q05ccpCaNzNnrQcGz3a3fOfYuf+8Z7huGMuEGOQAcSlr1ll/imCNkvsxfgNEOAFA7Ud9sbD9GjJ3HOqlq/aI5lm9HTIfKtRHOT3w6ERR9c1Yg1n4vNi2YFDL5KHVIaEWBXAevWJiFOVvUqOBVofIsJWCi3WTGSdmIi9UquwZiI1E6mZSM1EqmAi6cfDZ2YiTtPCTjVMJE6TVTARqyns9WUi6Zfh80wkuoDKmcg5TUXM9SOoyPwpVAnzMKd5zvORaEz7eRjJSeI0FaqU+HrjwUBn+9J4jOUDkzh2bsAjYzse86g+89cSO0TZJp1lYa9Phj79KikzScy6S+wRr4RYSP3TMbZIV9QRtkj6LMsWxy/PEmPEq6/QFPGxDUUSli7jUhuY68+tf7IcFg0QXdm5WHbI14sk61ZVsLfk0/R1I+uiKnuZ7wfWmKyv1vPVmqyvE1mnq2S1mqvXXL3m6jVXr4SrJ1/Bn5mriyYWFT01NFmyCqpelG7Xhqgn5xssEHU7dUU5UbdPSNSteaJujs99uUQ94+ElxDQLxpQ0Cc7WmajHVLzEHtE6SGk6YPOap//MeLr9gnl6VS/KxSefrT1PX623oVeZp6/W6wc1T18nns5WqrpYE/WaqNdEvSbqlRD15CyHsxJ1/Q/EW6wiom7SZBVMnTVht43EXVe6npzVsUDX4YLtHPF6r3USnk7mebo56nqep+vxjP1fDFPPiHgxH8tFYyqhQ6x1ZuqmuFXM07NVkL5gkDTUfP1nxdfpC+brVb1OWnYg4trx9dX6amCVCftqvYJQE/Z1Iux8pdJWTdhrwl4T9pqwV0LYk7O9KyDsnKBqCHucJqsg7LwJYXa0VD9zwm4Ocy8g7PqC8VT58/Vjv8mdP82zlTI+h5c8X6fRmC+EuOd4eSlxT6Iy5U8crfW78Bk5L2Hv2ZLIPg/gcEf9Vvxqs3f49f/r+tAZ4agAAA==";

const materialOracle = JSON.parse(readFileSync(new URL("./fixtures/candidate-data-signature-material.json", import.meta.url), "utf8"));
assert.equal(materialOracle.synthetic_fixture, true);
function fixture(compressed = COMPLETE_FIXTURE) {
  const snapshot = JSON.parse(gunzipSync(Buffer.from(compressed, "base64")).toString("utf8"));
  const digest = createHash("sha256").update(compressed).digest("hex");
  snapshot.candidateHealth.signature_material = structuredClone(materialOracle.materials[digest]);
  return snapshot;
}

function renamed(snapshot, repo, runId) {
  const copy = structuredClone(snapshot);
  copy.repo = repo;
  copy.runId = runId;
  for (const document of [copy.summary, copy.metrics, copy.coverage,
    copy.candidateHealth, copy.candidateExplanation].filter(Boolean)) {
    document.repo = repo;
    document.source_run_id = runId;
  }
  for (const row of copy.metrics.items) {
    row.repo = repo;
    row.source_run_id = runId;
  }
  return copy;
}

function codedFailure(operation, code) {
  assert.throws(operation, error => error?.code === code);
}

function response(payload, status = 200) {
  return { ok: status >= 200 && status < 300, status, json: async () => payload };
}

function controlDocument() {
  return { querySelector: selector => {
    assert.equal(selector, 'meta[name="project-health-session"]');
    return { getAttribute: name => name === "content" ? "synthetic-control-session" : "" };
  } };
}

function installCandidateApi(snapshot, calls, { missingCandidate = false, errorCandidate = false } = {}) {
  const route = async (url, options) => {
    const parsed = new URL(url, "http://local.test");
    const resource = parsed.pathname.split("/").at(-1);
    const model = parsed.searchParams.get("model") || "baseline-v1";
    calls.push({ resource, model, url, options });
    if (resource === "summary") return response(snapshot.summary);
    if (resource === "metrics") return response(snapshot.metrics);
    if (resource === "coverage") return response(snapshot.coverage);
    if (resource === "health" && model === "candidate-v1") {
      if (errorCandidate) return response({ detail: "candidate read failed" }, 500);
      return missingCandidate ? response({ detail: "missing candidate" }, 404) : response(snapshot.candidateHealth);
    }
    if (resource === "health-explanation" && model === "candidate-v1") {
      if (errorCandidate) return response({ detail: "candidate explanation read failed" }, 500);
      return missingCandidate ? response({ detail: "missing candidate explanation" }, 404) : response(snapshot.candidateExplanation);
    }
    return response({ detail: "old optional model not generated" }, 404);
  };
  return route;
}

test("candidate parameter projection accepts only the frozen complete model", () => {
  const snapshot = fixture();
  const parameters = candidateModelParameters(snapshot.candidateHealth.model);
  assert.equal(parameters.name, "candidate-v1");
  assert.deepEqual(parameters.candidate_scoring, {
    version: 1,
    curve: "rational-anchor75-v1",
    min_samples: 3,
    minimum_weight: 0.6,
    history_months: 3
  });
  const changed = structuredClone(snapshot.candidateHealth.model);
  changed.candidate_scoring.curve = "another-curve";
  assert.equal(candidateModelParameters(changed), null);
  changed.candidate_scoring.curve = "rational-anchor75-v1";
  changed.extra = true;
  assert.equal(candidateModelParameters(changed), null);
});

test("candidate pair validates identity, fixed inputs, saved scores, explanations and evidence signatures", () => {
  const snapshot = fixture();
  const before = structuredClone(snapshot);
  const candidate = validateCandidateSnapshot(snapshot);
  assert.equal(candidate.modelId, "candidate-v1");
  assert.equal(candidate.parameterSignature, snapshot.candidateHealth.candidate.parameter_signature);
  assert.equal(candidate.periods[0].score, snapshot.candidateHealth.periods[0].score);
  assert.deepEqual(Object.keys(candidate.periods[0].subitemSignatures), [
    "commit_count", "issue_opened_count", "pr_opened_count", "release_count",
    "active_contributor_count", "pr_merge_rate", "issue_closed_median_days", "pr_merged_median_days"
  ]);
  assert.equal(Object.isFrozen(candidate.periods[0].historyBasis), true);
  assert.deepEqual(snapshot, before);
  assert.equal(validateCandidateSnapshot({}), null);

  const incomplete = { ...snapshot, candidateExplanation: null };
  codedFailure(() => validateCandidateSnapshot(incomplete), "incomplete_candidate_pair");
  const badIdentity = structuredClone(snapshot);
  badIdentity.candidateHealth.source_run_id = "another-run";
  codedFailure(() => validateCandidateSnapshot(badIdentity), "candidate_identity_or_metadata_invalid");
  const badMetricsIdentity = structuredClone(snapshot);
  badMetricsIdentity.metrics.source_run_id = "another-run";
  codedFailure(() => validateCandidateSnapshot(badMetricsIdentity), "candidate_snapshot_artifact_identity_mismatch");
  const badScore = structuredClone(snapshot);
  badScore.candidateHealth.periods[0].score += 1;
  codedFailure(() => validateCandidateSnapshot(badScore), "candidate_score_mismatch");
  const changedMetric = structuredClone(snapshot);
  changedMetric.metrics.items[0].commit_count += 1;
  codedFailure(() => validateCandidateSnapshot(changedMetric), "candidate_subitem_mismatch");
  const changedContribution = structuredClone(snapshot);
  changedContribution.candidateExplanation.periods[0].components[0].contribution += 0.001;
  codedFailure(() => validateCandidateSnapshot(changedContribution), "candidate_explanation_component_mismatch");
  const changedSignature = structuredClone(snapshot);
  changedSignature.candidateHealth.periods[0].evidence.subitems.commit_count.signature = "0".repeat(64);
  codedFailure(() => validateCandidateSnapshot(changedSignature), "candidate_subitem_mismatch");
  const changedAggregate = structuredClone(snapshot);
  changedAggregate.candidateHealth.overall_score += 1;
  codedFailure(() => validateCandidateSnapshot(changedAggregate), "candidate_aggregate_mismatch");
  const changedTrend = structuredClone(snapshot);
  changedTrend.candidateHealth.periods[0].trend = "down";
  codedFailure(() => validateCandidateSnapshot(changedTrend), "candidate_monthly_trend_mismatch");
  const changedReference = structuredClone(snapshot);
  changedReference.candidateExplanation.periods[0].inputs[0].reference = 7;
  codedFailure(() => validateCandidateSnapshot(changedReference), "candidate_explanation_input_mismatch");
  const changedInputCap = structuredClone(snapshot);
  changedInputCap.candidateExplanation.periods[0].inputs[6].cap = 20;
  codedFailure(() => validateCandidateSnapshot(changedInputCap), "candidate_explanation_input_mismatch");
  const changedRule = structuredClone(snapshot);
  changedRule.candidateExplanation.periods[0].inputs[0].rule = "100 × value / anchor";
  codedFailure(() => validateCandidateSnapshot(changedRule), "candidate_explanation_input_mismatch");
  const changedUnit = structuredClone(snapshot);
  changedUnit.candidateExplanation.periods[0].inputs[0].unit = "个/月";
  codedFailure(() => validateCandidateSnapshot(changedUnit), "candidate_explanation_input_mismatch");
  const changedPeriodSignature = structuredClone(snapshot);
  changedPeriodSignature.candidateHealth.periods[0].evidence.period_signature = "a".repeat(64);
  codedFailure(() => validateCandidateSnapshot(changedPeriodSignature), "candidate_period_signature_mismatch");
});

test("multi-month history and monthly change remain self-contained saved evidence", () => {
  const snapshot = fixture(MULTI_MONTH_FIXTURE);
  const candidate = validateCandidateSnapshot(snapshot);
  const april = candidate.periods.find(period => period.period === "2026-04");
  assert.deepEqual(april.historyBasis.periods, ["2026-01", "2026-02", "2026-03"]);
  assert.equal(april.historyBasis.reason, null);
  assert.equal(candidate.periods[4].score, snapshot.candidateHealth.periods[4].score);

  const changedBasis = structuredClone(snapshot);
  changedBasis.candidateHealth.periods[1].evidence.comparison_basis.score += 1;
  changedBasis.candidateHealth.periods[1].score_change -= 1;
  codedFailure(() => validateCandidateSnapshot(changedBasis), "candidate_comparison_basis_mismatch");

  const changedChange = structuredClone(snapshot);
  changedChange.candidateExplanation.periods[1].change.components[0].delta += 0.5;
  codedFailure(() => validateCandidateSnapshot(changedChange), "candidate_explanation_change_mismatch");
  const changedRounding = structuredClone(snapshot);
  changedRounding.candidateExplanation.periods[1].change.rounding_delta = 0.5;
  codedFailure(() => validateCandidateSnapshot(changedRounding), "candidate_explanation_change_mismatch");
  const changedWeights = structuredClone(snapshot);
  changedWeights.candidateExplanation.periods[1].change.components[0].previous_effective_weight = 0.5;
  codedFailure(() => validateCandidateSnapshot(changedWeights), "candidate_explanation_change_mismatch");
  const changedExplanationLabel = structuredClone(snapshot);
  changedExplanationLabel.candidateExplanation.periods[1].components[0].label = "提交";
  codedFailure(() => validateCandidateSnapshot(changedExplanationLabel), "candidate_explanation_component_mismatch");
});

test("unknown source and low PR samples remain saved evidence and never become a candidate score", () => {
  const unknown = fixture(UNKNOWN_FIXTURE);
  const candidate = validateCandidateSnapshot(unknown);
  assert.equal(candidate.periods[0].score, null);
  assert.equal(candidate.periods[0].components.activity, null);
  assert.equal(candidate.periods[0].totalScoreLimitation, "source_metadata_unavailable");
  assert.deepEqual(buildRunEvidenceSnapshot(unknown).models.candidate.rankablePeriods, []);

  const lowSamples = fixture(LOW_SAMPLE_FIXTURE);
  const lowCandidate = validateCandidateSnapshot(lowSamples);
  assert.equal(lowSamples.candidateHealth.periods[0].score, 69.91);
  assert.equal(lowSamples.candidateHealth.periods[0].evidence.subitems.pr_merge_rate.reason, "insufficient_samples");
  assert.equal(lowCandidate.periods[0].score, lowSamples.candidateHealth.periods[0].score);
});

test("candidate comparison is opt-in, uses saved score and blocks different evidence signatures", () => {
  const first = fixture();
  const second = renamed(first, "example/other", "run-other");
  const result = buildComparisonSnapshot({ mode: "repositories", snapshots: [first, second] });
  assert.deepEqual(result.models.candidate.rankablePeriods, ["2026-01"]);
  assert.equal(result.models.candidate.periods[0].items[0].score, first.candidateHealth.periods[0].score);
  assert.equal(result.models.candidate.calibrationStatus, "unvalidated");

  const oldOnly = structuredClone(first);
  oldOnly.candidateHealth = null;
  oldOnly.candidateExplanation = null;
  const oldOnlySecond = renamed(oldOnly, "example/second", "run-second");
  const oldResult = buildComparisonSnapshot({ mode: "repositories", snapshots: [oldOnly, oldOnlySecond] });
  assert.deepEqual(Object.keys(oldResult.models), ["baseline", "calibrated"]);

  const low = renamed(fixture(LOW_SAMPLE_FIXTURE), "example/low", "run-low");
  const mixedEvidence = buildComparisonSnapshot({ mode: "repositories", snapshots: [first, low] });
  assert.deepEqual(mixedEvidence.models.candidate.rankablePeriods, []);
  assert.ok(mixedEvidence.models.candidate.periods[0].reasons.includes("candidate_input_signature_mismatch"));
  assert.ok(mixedEvidence.models.candidate.periods[0].reasons.includes("candidate_subitem_signature_mismatch"));
});

test("candidate documents participate in Commit-time projection and preserve the existing gate", () => {
  const snapshot = fixture();
  const projected = commitTimeBasisSourceEvidence(snapshot);
  assert.ok(Object.hasOwn(projected, "candidateHealth"));
  assert.ok(Object.hasOwn(projected, "candidateExplanation"));
  assert.equal(commitTimeBasisEvidence(snapshot).some(item => item.source === "candidate_health"), true);
  const conflict = structuredClone(snapshot);
  conflict.candidateHealth.source.commit_time_basis = "committed_at";
  assert.equal(resolveSnapshotCommitTimeBasis(conflict).status, "mismatch");
  const oldProjection = commitTimeBasisSourceEvidence({
    summary: snapshot.summary, health: null, healthExplanation: null,
    calibratedHealth: null, calibratedExplanation: null, coverage: snapshot.coverage
  });
  assert.equal(Object.hasOwn(oldProjection, "candidateHealth"), false);
  assert.equal(Object.hasOwn(oldProjection, "candidateExplanation"), false);
});

test("candidate marker is preserved and API reads a strict pair only when listed", async () => {
  const snapshot = fixture();
  const run = {
    schema_version: 1,
    repo: snapshot.repo,
    source_run_id: snapshot.runId,
    candidate_health_available: true
  };
  assert.equal(runFromAnalysisItem(run).candidate_health_available, true);
  const oldDocument = globalThis.document;
  const oldFetch = globalThis.fetch;
  try {
    globalThis.document = controlDocument();
    const candidateCalls = [];
    globalThis.fetch = installCandidateApi(snapshot, candidateCalls);
    const loaded = await readRunSnapshot(run, { startPeriod: "2026-01", endPeriod: "2026-01" });
    assert.ok(loaded.candidateHealth);
    assert.ok(loaded.candidateExplanation);
    assert.equal(candidateCalls.filter(item => item.model === "candidate-v1").length, 2);
    assert.equal(candidateCalls.length, 9);

    const oldCalls = [];
    globalThis.fetch = installCandidateApi(snapshot, oldCalls);
    const oldRun = { ...run };
    delete oldRun.candidate_health_available;
    const oldLoaded = await readRunSnapshot(oldRun, { startPeriod: "2026-01", endPeriod: "2026-01" });
    assert.equal(Object.hasOwn(oldLoaded, "candidateHealth"), false);
    assert.equal(Object.hasOwn(oldLoaded, "candidateExplanation"), false);
    assert.equal(oldCalls.length, 7);

    for (const version of [undefined, 2]) {
      const legacyProtocol = fixture();
      if (version === undefined) delete legacyProtocol.candidateHealth.signature_material;
      else legacyProtocol.candidateHealth.signature_material.version = version;
      globalThis.fetch = installCandidateApi(legacyProtocol, []);
      await assert.rejects(
        readRunSnapshot(run, { startPeriod: "2026-01", endPeriod: "2026-01" }),
        error => error instanceof ComparisonReadError && error.code === "candidate_protocol_unavailable"
      );
    }

    globalThis.fetch = installCandidateApi(snapshot, [], { missingCandidate: true });
    await assert.rejects(
      readRunSnapshot(run, { startPeriod: "2026-01", endPeriod: "2026-01" }),
      error => error instanceof ComparisonReadError && error.code === "candidate_missing"
    );
    globalThis.fetch = installCandidateApi(snapshot, [], { errorCandidate: true });
    await assert.rejects(
      readRunSnapshot(run, { startPeriod: "2026-01", endPeriod: "2026-01" }),
      error => error instanceof ComparisonReadError && error.code === "read_failed" && error.status === 500
    );

    const repositoryIdentity = {
      platform: "gitlab",
      instance_url: "https://gitlab.example.test",
      remote_id: "42",
      path: "group/project",
      visibility: "private",
      repository_id: `gitlab-${"a".repeat(64)}`
    };
    const v2Summary = {
      ...snapshot.summary,
      schema_version: 2,
      repo: repositoryIdentity.path,
      repository_identity: repositoryIdentity
    };
    const v2Metrics = {
      ...snapshot.metrics,
      schema_version: 2,
      repo: repositoryIdentity.path,
      repository_identity: repositoryIdentity,
      items: snapshot.metrics.items.map(row => ({
        ...row,
        schema_version: 2,
        repo: repositoryIdentity.path,
        repository_id: repositoryIdentity.repository_id
      }))
    };
    const v2Coverage = {
      ...snapshot.coverage,
      version: 2,
      schema_version: 2,
      repo: repositoryIdentity.path,
      repository_identity: repositoryIdentity
    };
    const v2Run = {
      schema_version: 2,
      repository_identity: repositoryIdentity,
      repo: repositoryIdentity.path,
      source_run_id: snapshot.runId,
      candidate_health_available: true
    };
    const v2Calls = [];
    globalThis.fetch = async (url, options) => {
      const parsed = new URL(url, "http://local.test");
      const resource = parsed.pathname.split("/").at(-1);
      const model = parsed.searchParams.get("model") || "baseline-v1";
      v2Calls.push({ url, options, resource, model });
      if (resource === "summary") return response(v2Summary);
      if (resource === "metrics") return response(v2Metrics);
      if (resource === "coverage") return response(v2Coverage);
      return response({ detail: "synthetic candidate not found" }, 404);
    };
    await assert.rejects(
      readRunSnapshot(v2Run, { startPeriod: "2026-01", endPeriod: "2026-01" }),
      error => error instanceof ComparisonReadError && error.code === "candidate_missing"
    );
    const v2CandidateCalls = v2Calls.filter(item => item.model === "candidate-v1");
    assert.equal(v2CandidateCalls.length, 2);
    const expectedV2Prefix = `/api/v1/control/repositories/${repositoryIdentity.repository_id}/runs/${snapshot.runId}/`;
    assert.ok(v2CandidateCalls.every(item => new URL(item.url, "http://local.test").pathname
      .startsWith(expectedV2Prefix)), JSON.stringify({
      expectedV2Prefix,
      paths: v2CandidateCalls.map(item => new URL(item.url, "http://local.test").pathname)
    }));
    assert.ok(v2CandidateCalls.every(item => item.options.headers["X-Project-Health-Session"] === "synthetic-control-session"));
  } finally {
    globalThis.document = oldDocument;
    globalThis.fetch = oldFetch;
  }
});

test("comparison loader validates listed candidate pairs and keeps retries item-scoped", async () => {
  const snapshot = fixture();
  const run = {
    schema_version: 1,
    repo: snapshot.repo,
    source_run_id: snapshot.runId,
    candidate_health_available: true
  };
  const loader = createComparisonLoader({ loadSnapshot: async () => snapshot });
  await loader.load([run], { startPeriod: "2026-01", endPeriod: "2026-01" });
  assert.equal(loader.state.items[0].status, "success");
  assert.ok(loader.state.items[0].snapshot.candidateHealth);
  loader.dispose();
});


test("page resumed reason respects source and window precedence", async () => {
  const { resourceReason } = await import("../src/candidateHealth.js");
  const source = { schema_version: 1, requested_window: { start: "2026-01-01T00:00:00Z", end_exclusive: "2026-02-01T00:00:00Z" }, resources: { commits: { collection: { status: "success" }, processing: { status: "success", invalid: 0 } }, issues: { collection: { status: "success" }, processing: { status: "success", invalid: 0 } } }, resource_provenance: { resources: { commits: { source: "page_resumed" } } } };
  assert.equal(resourceReason(source, "2026-01", "commits"), "pagination_drift_unknown");
  assert.equal(resourceReason(source, "2026-01", "issues"), null);
  source.resources.commits.processing.invalid = 1;
  assert.equal(resourceReason(source, "2026-01", "commits"), "invalid_records_excluded");
  assert.equal(resourceReason(source, "2025-12", "commits"), "outside_requested_window");
});
