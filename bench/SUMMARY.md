# Benchmark summary

80 synthetic worlds (20 seeds x 4 variants); coverage = mean over seeds of empirical coverage of the hidden next print; ci95 = 1.96 x standard error across seeds.

## Coverage (illiquid regime)

| variant | method | regime | nominal | mean | ci95 | min | max | runs | median_width_bps | mean_interval_score |
|---|---|---|---|---|---|---|---|---|---|---|
| baseline | gaussian | illiquid | 0.500 | 0.539 | 0.029 | 0.428 | 0.683 | 20.000 | 28.738 | 63.535 |
| baseline | gaussian | illiquid | 0.800 | 0.769 | 0.025 | 0.664 | 0.885 | 20.000 | 54.604 | 99.929 |
| baseline | gaussian | illiquid | 0.900 | 0.849 | 0.019 | 0.756 | 0.923 | 20.000 | 70.083 | 132.707 |
| baseline | gaussian | illiquid | 0.950 | 0.891 | 0.017 | 0.805 | 0.951 | 20.000 | 83.509 | 175.511 |
| baseline | mondrian | illiquid | 0.500 | 0.501 | 0.014 | 0.443 | 0.569 | 20.000 | 26.773 | 60.844 |
| baseline | mondrian | illiquid | 0.800 | 0.808 | 0.013 | 0.725 | 0.859 | 20.000 | 53.574 | 88.091 |
| baseline | mondrian | illiquid | 0.900 | 0.913 | 0.011 | 0.867 | 0.952 | 20.000 | 73.903 | 108.895 |
| baseline | mondrian | illiquid | 0.950 | 0.956 | 0.010 | 0.904 | 0.985 | 20.000 | 91.662 | 129.726 |
| baseline | split | illiquid | 0.500 | 0.499 | 0.013 | 0.447 | 0.548 | 20.000 | 25.934 | 60.688 |
| baseline | split | illiquid | 0.800 | 0.800 | 0.013 | 0.725 | 0.851 | 20.000 | 52.055 | 87.594 |
| baseline | split | illiquid | 0.900 | 0.905 | 0.010 | 0.837 | 0.940 | 20.000 | 69.898 | 106.902 |
| baseline | split | illiquid | 0.950 | 0.957 | 0.007 | 0.912 | 0.981 | 20.000 | 88.181 | 126.731 |
| baseline | weighted | illiquid | 0.500 | 0.506 | 0.025 | 0.436 | 0.622 | 20.000 | 26.631 | 61.012 |
| baseline | weighted | illiquid | 0.800 | 0.803 | 0.027 | 0.677 | 0.952 | 20.000 | 53.787 | 89.342 |
| baseline | weighted | illiquid | 0.900 | 0.911 | 0.011 | 0.870 | 0.975 | 20.000 | 72.510 | 109.001 |
| baseline | weighted | illiquid | 0.950 | 0.967 | 0.008 | 0.922 | 0.994 | 20.000 | 100.413 | 158.672 |
| heavy_tail | gaussian | illiquid | 0.500 | 0.807 | 0.014 | 0.723 | 0.864 | 20.000 | 61.510 | 78.387 |
| heavy_tail | gaussian | illiquid | 0.800 | 0.948 | 0.006 | 0.918 | 0.978 | 20.000 | 116.871 | 130.005 |
| heavy_tail | gaussian | illiquid | 0.900 | 0.975 | 0.004 | 0.959 | 0.991 | 20.000 | 150.002 | 163.961 |
| heavy_tail | gaussian | illiquid | 0.950 | 0.985 | 0.002 | 0.978 | 0.994 | 20.000 | 178.739 | 195.412 |
| heavy_tail | mondrian | illiquid | 0.500 | 0.521 | 0.021 | 0.424 | 0.610 | 20.000 | 28.571 | 63.186 |
| heavy_tail | mondrian | illiquid | 0.800 | 0.810 | 0.015 | 0.734 | 0.872 | 20.000 | 55.660 | 92.607 |
| heavy_tail | mondrian | illiquid | 0.900 | 0.912 | 0.010 | 0.880 | 0.952 | 20.000 | 77.644 | 115.455 |
| heavy_tail | mondrian | illiquid | 0.950 | 0.969 | 0.007 | 0.930 | 0.991 | 20.000 | 113.222 | 153.575 |
| heavy_tail | split | illiquid | 0.500 | 0.512 | 0.018 | 0.424 | 0.581 | 20.000 | 27.261 | 62.919 |
| heavy_tail | split | illiquid | 0.800 | 0.803 | 0.014 | 0.739 | 0.849 | 20.000 | 53.853 | 91.942 |
| heavy_tail | split | illiquid | 0.900 | 0.909 | 0.009 | 0.876 | 0.947 | 20.000 | 74.057 | 114.020 |
| heavy_tail | split | illiquid | 0.950 | 0.968 | 0.008 | 0.912 | 0.989 | 20.000 | 103.250 | 143.563 |
| heavy_tail | weighted | illiquid | 0.500 | 0.509 | 0.030 | 0.378 | 0.619 | 20.000 | 27.389 | 63.157 |
| heavy_tail | weighted | illiquid | 0.800 | 0.812 | 0.023 | 0.714 | 0.917 | 20.000 | 55.267 | 93.143 |
| heavy_tail | weighted | illiquid | 0.900 | 0.902 | 0.020 | 0.813 | 0.992 | 20.000 | 76.145 | 120.086 |
| heavy_tail | weighted | illiquid | 0.950 | 0.968 | 0.009 | 0.925 | 1.000 | 20.000 | 127.046 | 224.663 |
| nonlinear | gaussian | illiquid | 0.500 | 0.537 | 0.028 | 0.440 | 0.651 | 20.000 | 29.696 | 68.835 |
| nonlinear | gaussian | illiquid | 0.800 | 0.766 | 0.023 | 0.668 | 0.857 | 20.000 | 56.422 | 110.687 |
| nonlinear | gaussian | illiquid | 0.900 | 0.840 | 0.018 | 0.763 | 0.915 | 20.000 | 72.418 | 150.758 |
| nonlinear | gaussian | illiquid | 0.950 | 0.883 | 0.015 | 0.814 | 0.943 | 20.000 | 86.291 | 206.238 |
| nonlinear | mondrian | illiquid | 0.500 | 0.514 | 0.018 | 0.449 | 0.602 | 20.000 | 28.996 | 65.693 |
| nonlinear | mondrian | illiquid | 0.800 | 0.804 | 0.013 | 0.728 | 0.847 | 20.000 | 55.954 | 95.589 |
| nonlinear | mondrian | illiquid | 0.900 | 0.903 | 0.011 | 0.843 | 0.934 | 20.000 | 75.190 | 117.505 |
| nonlinear | mondrian | illiquid | 0.950 | 0.952 | 0.010 | 0.902 | 0.985 | 20.000 | 94.986 | 140.683 |
| nonlinear | split | illiquid | 0.500 | 0.498 | 0.015 | 0.444 | 0.557 | 20.000 | 27.366 | 65.419 |
| nonlinear | split | illiquid | 0.800 | 0.799 | 0.013 | 0.734 | 0.843 | 20.000 | 54.357 | 95.322 |
| nonlinear | split | illiquid | 0.900 | 0.896 | 0.011 | 0.838 | 0.931 | 20.000 | 72.328 | 116.441 |
| nonlinear | split | illiquid | 0.950 | 0.947 | 0.009 | 0.899 | 0.976 | 20.000 | 90.125 | 138.516 |
| nonlinear | weighted | illiquid | 0.500 | 0.513 | 0.029 | 0.393 | 0.636 | 20.000 | 28.450 | 65.779 |
| nonlinear | weighted | illiquid | 0.800 | 0.802 | 0.015 | 0.715 | 0.857 | 20.000 | 54.763 | 95.610 |
| nonlinear | weighted | illiquid | 0.900 | 0.896 | 0.017 | 0.762 | 0.941 | 20.000 | 72.552 | 117.691 |
| nonlinear | weighted | illiquid | 0.950 | 0.957 | 0.011 | 0.895 | 0.996 | 20.000 | 101.346 | inf |
| stress | gaussian | illiquid | 0.500 | 0.512 | 0.026 | 0.423 | 0.626 | 20.000 | 31.793 | 82.428 |
| stress | gaussian | illiquid | 0.800 | 0.733 | 0.021 | 0.650 | 0.820 | 20.000 | 60.407 | 135.571 |
| stress | gaussian | illiquid | 0.900 | 0.806 | 0.018 | 0.736 | 0.892 | 20.000 | 77.532 | 189.694 |
| stress | gaussian | illiquid | 0.950 | 0.853 | 0.015 | 0.781 | 0.921 | 20.000 | 92.385 | 267.612 |
| stress | mondrian | illiquid | 0.500 | 0.509 | 0.018 | 0.435 | 0.570 | 20.000 | 32.842 | 78.724 |
| stress | mondrian | illiquid | 0.800 | 0.822 | 0.014 | 0.746 | 0.871 | 20.000 | 68.091 | 116.249 |
| stress | mondrian | illiquid | 0.900 | 0.918 | 0.008 | 0.885 | 0.951 | 20.000 | 93.985 | 145.462 |
| stress | mondrian | illiquid | 0.950 | 0.962 | 0.007 | 0.915 | 0.986 | 20.000 | 124.430 | 179.671 |
| stress | split | illiquid | 0.500 | 0.509 | 0.017 | 0.443 | 0.564 | 20.000 | 32.770 | 78.583 |
| stress | split | illiquid | 0.800 | 0.813 | 0.013 | 0.750 | 0.874 | 20.000 | 65.592 | 115.188 |
| stress | split | illiquid | 0.900 | 0.910 | 0.009 | 0.865 | 0.946 | 20.000 | 88.831 | 142.103 |
| stress | split | illiquid | 0.950 | 0.959 | 0.007 | 0.934 | 0.989 | 20.000 | 114.813 | 171.897 |
| stress | weighted | illiquid | 0.500 | 0.507 | 0.029 | 0.356 | 0.643 | 20.000 | 32.733 | 78.821 |
| stress | weighted | illiquid | 0.800 | 0.808 | 0.024 | 0.714 | 0.900 | 20.000 | 65.850 | 116.310 |
| stress | weighted | illiquid | 0.900 | 0.912 | 0.017 | 0.828 | 0.965 | 20.000 | 92.021 | 145.707 |
| stress | weighted | illiquid | 0.950 | 0.968 | 0.009 | 0.927 | 0.995 | 20.000 | 133.888 | 209.284 |

## Coverage (liquid regime)

| variant | method | regime | nominal | mean | ci95 | min | max | runs | median_width_bps | mean_interval_score |
|---|---|---|---|---|---|---|---|---|---|---|
| baseline | gaussian | liquid | 0.500 | 0.708 | 0.024 | 0.607 | 0.824 | 20.000 | 28.738 | 42.832 |
| baseline | gaussian | liquid | 0.800 | 0.899 | 0.015 | 0.822 | 0.957 | 20.000 | 54.604 | 67.573 |
| baseline | gaussian | liquid | 0.900 | 0.946 | 0.010 | 0.896 | 0.984 | 20.000 | 70.083 | 85.015 |
| baseline | gaussian | liquid | 0.950 | 0.968 | 0.008 | 0.923 | 0.993 | 20.000 | 83.509 | 102.778 |
| baseline | mondrian | liquid | 0.500 | 0.516 | 0.020 | 0.438 | 0.608 | 20.000 | 16.648 | 38.715 |
| baseline | mondrian | liquid | 0.800 | 0.823 | 0.014 | 0.748 | 0.872 | 20.000 | 33.352 | 56.483 |
| baseline | mondrian | liquid | 0.900 | 0.916 | 0.009 | 0.883 | 0.947 | 20.000 | 45.233 | 69.438 |
| baseline | mondrian | liquid | 0.950 | 0.968 | 0.005 | 0.949 | 0.986 | 20.000 | 59.331 | 84.244 |
| baseline | split | liquid | 0.500 | 0.518 | 0.016 | 0.451 | 0.575 | 20.000 | 16.670 | 38.631 |
| baseline | split | liquid | 0.800 | 0.819 | 0.012 | 0.759 | 0.868 | 20.000 | 33.455 | 55.920 |
| baseline | split | liquid | 0.900 | 0.913 | 0.007 | 0.879 | 0.934 | 20.000 | 44.955 | 68.652 |
| baseline | split | liquid | 0.950 | 0.962 | 0.005 | 0.944 | 0.984 | 20.000 | 56.741 | 81.659 |
| baseline | weighted | liquid | 0.500 | 0.534 | 0.035 | 0.379 | 0.702 | 20.000 | 17.495 | 38.931 |
| baseline | weighted | liquid | 0.800 | 0.825 | 0.019 | 0.711 | 0.894 | 20.000 | 34.476 | 56.418 |
| baseline | weighted | liquid | 0.900 | 0.914 | 0.013 | 0.851 | 0.955 | 20.000 | 46.139 | 69.487 |
| baseline | weighted | liquid | 0.950 | 0.962 | 0.010 | 0.920 | 0.999 | 20.000 | 65.368 | inf |
| heavy_tail | gaussian | liquid | 0.500 | 0.919 | 0.007 | 0.883 | 0.947 | 20.000 | 61.510 | 66.218 |
| heavy_tail | gaussian | liquid | 0.800 | 0.988 | 0.002 | 0.980 | 0.996 | 20.000 | 116.871 | 119.459 |
| heavy_tail | gaussian | liquid | 0.900 | 0.995 | 0.001 | 0.988 | 0.999 | 20.000 | 150.002 | 152.500 |
| heavy_tail | gaussian | liquid | 0.950 | 0.997 | 0.001 | 0.989 | 1.000 | 20.000 | 178.739 | 181.532 |
| heavy_tail | mondrian | liquid | 0.500 | 0.535 | 0.023 | 0.437 | 0.649 | 20.000 | 17.713 | 40.203 |
| heavy_tail | mondrian | liquid | 0.800 | 0.827 | 0.015 | 0.776 | 0.880 | 20.000 | 35.076 | 58.996 |
| heavy_tail | mondrian | liquid | 0.900 | 0.928 | 0.010 | 0.876 | 0.973 | 20.000 | 50.049 | 74.190 |
| heavy_tail | mondrian | liquid | 0.950 | 0.976 | 0.008 | 0.933 | 0.999 | 20.000 | 77.586 | 111.725 |
| heavy_tail | split | liquid | 0.500 | 0.535 | 0.020 | 0.430 | 0.614 | 20.000 | 17.691 | 40.029 |
| heavy_tail | split | liquid | 0.800 | 0.825 | 0.014 | 0.767 | 0.882 | 20.000 | 34.976 | 58.632 |
| heavy_tail | split | liquid | 0.900 | 0.922 | 0.010 | 0.873 | 0.973 | 20.000 | 48.064 | 72.909 |
| heavy_tail | split | liquid | 0.950 | 0.974 | 0.007 | 0.926 | 0.995 | 20.000 | 66.963 | 92.526 |
| heavy_tail | weighted | liquid | 0.500 | 0.529 | 0.029 | 0.407 | 0.673 | 20.000 | 17.485 | 40.127 |
| heavy_tail | weighted | liquid | 0.800 | 0.832 | 0.022 | 0.744 | 0.913 | 20.000 | 35.883 | 59.417 |
| heavy_tail | weighted | liquid | 0.900 | 0.917 | 0.017 | 0.839 | 0.984 | 20.000 | 49.187 | 75.655 |
| heavy_tail | weighted | liquid | 0.950 | 0.968 | 0.014 | 0.890 | 1.000 | 20.000 | 109.577 | inf |
| nonlinear | gaussian | liquid | 0.500 | 0.715 | 0.023 | 0.631 | 0.822 | 20.000 | 29.696 | 44.148 |
| nonlinear | gaussian | liquid | 0.800 | 0.902 | 0.013 | 0.840 | 0.958 | 20.000 | 56.422 | 70.091 |
| nonlinear | gaussian | liquid | 0.900 | 0.948 | 0.009 | 0.901 | 0.986 | 20.000 | 72.418 | 88.689 |
| nonlinear | gaussian | liquid | 0.950 | 0.968 | 0.007 | 0.933 | 0.992 | 20.000 | 86.291 | 108.110 |
| nonlinear | mondrian | liquid | 0.500 | 0.521 | 0.016 | 0.442 | 0.582 | 20.000 | 17.253 | 39.798 |
| nonlinear | mondrian | liquid | 0.800 | 0.826 | 0.015 | 0.761 | 0.891 | 20.000 | 34.683 | 58.335 |
| nonlinear | mondrian | liquid | 0.900 | 0.917 | 0.010 | 0.873 | 0.964 | 20.000 | 45.964 | 72.104 |
| nonlinear | mondrian | liquid | 0.950 | 0.963 | 0.008 | 0.915 | 0.985 | 20.000 | 59.294 | 88.023 |
| nonlinear | split | liquid | 0.500 | 0.522 | 0.016 | 0.478 | 0.588 | 20.000 | 17.294 | 39.722 |
| nonlinear | split | liquid | 0.800 | 0.820 | 0.012 | 0.761 | 0.861 | 20.000 | 34.357 | 57.720 |
| nonlinear | split | liquid | 0.900 | 0.914 | 0.010 | 0.854 | 0.944 | 20.000 | 45.713 | 71.144 |
| nonlinear | split | liquid | 0.950 | 0.958 | 0.008 | 0.905 | 0.981 | 20.000 | 56.973 | 85.578 |
| nonlinear | weighted | liquid | 0.500 | 0.527 | 0.031 | 0.383 | 0.616 | 20.000 | 17.638 | 39.866 |
| nonlinear | weighted | liquid | 0.800 | 0.830 | 0.017 | 0.771 | 0.916 | 20.000 | 35.367 | 58.220 |
| nonlinear | weighted | liquid | 0.900 | 0.916 | 0.012 | 0.874 | 0.967 | 20.000 | 46.764 | 72.002 |
| nonlinear | weighted | liquid | 0.950 | 0.964 | 0.009 | 0.912 | 0.995 | 20.000 | 62.892 | inf |
| stress | gaussian | liquid | 0.500 | 0.695 | 0.021 | 0.646 | 0.801 | 20.000 | 31.793 | 52.907 |
| stress | gaussian | liquid | 0.800 | 0.874 | 0.014 | 0.821 | 0.932 | 20.000 | 60.407 | 85.347 |
| stress | gaussian | liquid | 0.900 | 0.923 | 0.009 | 0.889 | 0.957 | 20.000 | 77.532 | 110.862 |
| stress | gaussian | liquid | 0.950 | 0.948 | 0.007 | 0.915 | 0.975 | 20.000 | 92.385 | 140.682 |
| stress | mondrian | liquid | 0.500 | 0.554 | 0.016 | 0.502 | 0.624 | 20.000 | 20.883 | 48.279 |
| stress | mondrian | liquid | 0.800 | 0.839 | 0.012 | 0.797 | 0.904 | 20.000 | 41.134 | 72.590 |
| stress | mondrian | liquid | 0.900 | 0.930 | 0.007 | 0.895 | 0.953 | 20.000 | 56.427 | 91.650 |
| stress | mondrian | liquid | 0.950 | 0.974 | 0.005 | 0.953 | 0.992 | 20.000 | 75.604 | 124.043 |
| stress | split | liquid | 0.500 | 0.545 | 0.014 | 0.487 | 0.609 | 20.000 | 20.233 | 48.072 |
| stress | split | liquid | 0.800 | 0.839 | 0.008 | 0.816 | 0.884 | 20.000 | 40.471 | 71.013 |
| stress | split | liquid | 0.900 | 0.929 | 0.005 | 0.911 | 0.953 | 20.000 | 54.884 | 88.338 |
| stress | split | liquid | 0.950 | 0.971 | 0.005 | 0.946 | 0.991 | 20.000 | 70.806 | 108.101 |
| stress | weighted | liquid | 0.500 | 0.559 | 0.025 | 0.471 | 0.663 | 20.000 | 20.988 | 48.343 |
| stress | weighted | liquid | 0.800 | 0.840 | 0.018 | 0.757 | 0.916 | 20.000 | 41.201 | 71.783 |
| stress | weighted | liquid | 0.900 | 0.931 | 0.011 | 0.870 | 0.978 | 20.000 | 57.295 | 90.898 |
| stress | weighted | liquid | 0.950 | 0.975 | 0.007 | 0.936 | 0.996 | 20.000 | 79.785 | inf |

## Point accuracy (MAE vs hidden fair spread, bps)

| variant | regime | method | mean | ci95 | min | max | runs |
|---|---|---|---|---|---|---|---|
| baseline | illiquid | issuer curve | 25.971 | 0.808 | 23.299 | 29.797 | 20.000 |
| baseline | illiquid | last trade (stale) | 23.530 | 1.527 | 18.449 | 31.177 | 20.000 |
| baseline | illiquid | matrix pricing | 36.330 | 0.987 | 31.494 | 40.149 | 20.000 |
| baseline | illiquid | model | 15.968 | 0.596 | 13.751 | 18.708 | 20.000 |
| baseline | liquid | issuer curve | 22.460 | 0.494 | 19.780 | 24.495 | 20.000 |
| baseline | liquid | last trade (stale) | 9.973 | 0.429 | 8.198 | 11.630 | 20.000 |
| baseline | liquid | matrix pricing | 30.375 | 0.758 | 26.312 | 33.734 | 20.000 |
| baseline | liquid | model | 8.453 | 0.334 | 7.337 | 10.323 | 20.000 |
| heavy_tail | illiquid | issuer curve | 28.831 | 0.977 | 25.538 | 32.309 | 20.000 |
| heavy_tail | illiquid | last trade (stale) | 25.789 | 1.637 | 19.733 | 35.124 | 20.000 |
| heavy_tail | illiquid | matrix pricing | 36.890 | 1.052 | 31.796 | 40.661 | 20.000 |
| heavy_tail | illiquid | model | 17.010 | 0.630 | 14.545 | 19.457 | 20.000 |
| heavy_tail | liquid | issuer curve | 25.158 | 0.713 | 22.435 | 28.943 | 20.000 |
| heavy_tail | liquid | last trade (stale) | 14.375 | 0.895 | 10.907 | 18.556 | 20.000 |
| heavy_tail | liquid | matrix pricing | 30.752 | 0.781 | 26.621 | 34.210 | 20.000 |
| heavy_tail | liquid | model | 9.386 | 0.327 | 7.860 | 10.595 | 20.000 |
| nonlinear | illiquid | issuer curve | 30.365 | 0.878 | 27.979 | 34.003 | 20.000 |
| nonlinear | illiquid | last trade (stale) | 25.083 | 1.578 | 19.801 | 33.182 | 20.000 |
| nonlinear | illiquid | matrix pricing | 40.312 | 1.211 | 33.507 | 44.526 | 20.000 |
| nonlinear | illiquid | model | 17.547 | 0.660 | 14.843 | 21.035 | 20.000 |
| nonlinear | liquid | issuer curve | 25.441 | 0.643 | 22.715 | 28.366 | 20.000 |
| nonlinear | liquid | last trade (stale) | 9.980 | 0.427 | 8.208 | 11.576 | 20.000 |
| nonlinear | liquid | matrix pricing | 33.242 | 0.760 | 29.282 | 36.143 | 20.000 |
| nonlinear | liquid | model | 8.850 | 0.337 | 7.554 | 10.665 | 20.000 |
| stress | illiquid | issuer curve | 33.355 | 1.179 | 28.514 | 37.607 | 20.000 |
| stress | illiquid | last trade (stale) | 42.527 | 2.413 | 32.211 | 52.376 | 20.000 |
| stress | illiquid | matrix pricing | 55.501 | 2.404 | 46.166 | 67.521 | 20.000 |
| stress | illiquid | model | 21.835 | 0.843 | 19.113 | 25.153 | 20.000 |
| stress | liquid | issuer curve | 28.936 | 0.957 | 26.480 | 34.050 | 20.000 |
| stress | liquid | last trade (stale) | 11.037 | 0.512 | 9.385 | 12.967 | 20.000 |
| stress | liquid | matrix pricing | 46.731 | 1.543 | 40.954 | 55.080 | 20.000 |
| stress | liquid | model | 11.774 | 0.366 | 10.465 | 13.590 | 20.000 |

## Conditional coverage by rating tier (90 %)

| variant | regime | tier | method | mean | ci95 | min | max | runs |
|---|---|---|---|---|---|---|---|---|
| baseline | illiquid | T1 AAA..AA+ | conformal | 0.907 | 0.018 | 0.780 | 0.963 | 20.000 |
| baseline | illiquid | T1 AAA..AA+ | gaussian | 0.986 | 0.005 | 0.952 | 1.000 | 20.000 |
| baseline | illiquid | T2 AA..AA- | conformal | 0.917 | 0.014 | 0.853 | 0.970 | 20.000 |
| baseline | illiquid | T2 AA..AA- | gaussian | 0.929 | 0.021 | 0.822 | 0.982 | 20.000 |
| baseline | illiquid | T3 A+ & below | conformal | 0.915 | 0.016 | 0.851 | 0.966 | 20.000 |
| baseline | illiquid | T3 A+ & below | gaussian | 0.734 | 0.032 | 0.609 | 0.864 | 20.000 |
| baseline | liquid | T1 AAA..AA+ | conformal | 0.916 | 0.010 | 0.864 | 0.963 | 20.000 |
| baseline | liquid | T1 AAA..AA+ | gaussian | 0.995 | 0.002 | 0.985 | 1.000 | 20.000 |
| baseline | liquid | T2 AA..AA- | conformal | 0.903 | 0.019 | 0.791 | 0.970 | 20.000 |
| baseline | liquid | T2 AA..AA- | gaussian | 0.975 | 0.018 | 0.814 | 1.000 | 20.000 |
| baseline | liquid | T3 A+ & below | conformal | 0.920 | 0.012 | 0.866 | 0.975 | 20.000 |
| baseline | liquid | T3 A+ & below | gaussian | 0.873 | 0.024 | 0.752 | 0.959 | 20.000 |
| heavy_tail | illiquid | T1 AAA..AA+ | conformal | 0.910 | 0.015 | 0.815 | 0.960 | 20.000 |
| heavy_tail | illiquid | T1 AAA..AA+ | gaussian | 1.000 | 0.001 | 0.995 | 1.000 | 20.000 |
| heavy_tail | illiquid | T2 AA..AA- | conformal | 0.938 | 0.013 | 0.876 | 0.993 | 20.000 |
| heavy_tail | illiquid | T2 AA..AA- | gaussian | 0.997 | 0.003 | 0.975 | 1.000 | 20.000 |
| heavy_tail | illiquid | T3 A+ & below | conformal | 0.905 | 0.015 | 0.834 | 0.975 | 20.000 |
| heavy_tail | illiquid | T3 A+ & below | gaussian | 0.952 | 0.006 | 0.919 | 0.982 | 20.000 |
| heavy_tail | liquid | T1 AAA..AA+ | conformal | 0.935 | 0.010 | 0.889 | 0.979 | 20.000 |
| heavy_tail | liquid | T1 AAA..AA+ | gaussian | 1.000 | 0.000 | 0.997 | 1.000 | 20.000 |
| heavy_tail | liquid | T2 AA..AA- | conformal | 0.924 | 0.020 | 0.829 | 0.992 | 20.000 |
| heavy_tail | liquid | T2 AA..AA- | gaussian | 0.999 | 0.001 | 0.987 | 1.000 | 20.000 |
| heavy_tail | liquid | T3 A+ & below | conformal | 0.921 | 0.015 | 0.859 | 0.968 | 20.000 |
| heavy_tail | liquid | T3 A+ & below | gaussian | 0.987 | 0.003 | 0.968 | 0.996 | 20.000 |
| nonlinear | illiquid | T1 AAA..AA+ | conformal | 0.901 | 0.019 | 0.760 | 0.949 | 20.000 |
| nonlinear | illiquid | T1 AAA..AA+ | gaussian | 0.983 | 0.009 | 0.913 | 1.000 | 20.000 |
| nonlinear | illiquid | T2 AA..AA- | conformal | 0.912 | 0.021 | 0.798 | 0.975 | 20.000 |
| nonlinear | illiquid | T2 AA..AA- | gaussian | 0.924 | 0.021 | 0.819 | 0.973 | 20.000 |
| nonlinear | illiquid | T3 A+ & below | conformal | 0.899 | 0.015 | 0.807 | 0.953 | 20.000 |
| nonlinear | illiquid | T3 A+ & below | gaussian | 0.720 | 0.029 | 0.604 | 0.849 | 20.000 |
| nonlinear | liquid | T1 AAA..AA+ | conformal | 0.917 | 0.012 | 0.882 | 0.978 | 20.000 |
| nonlinear | liquid | T1 AAA..AA+ | gaussian | 0.995 | 0.002 | 0.985 | 1.000 | 20.000 |
| nonlinear | liquid | T2 AA..AA- | conformal | 0.907 | 0.023 | 0.744 | 0.976 | 20.000 |
| nonlinear | liquid | T2 AA..AA- | gaussian | 0.978 | 0.015 | 0.849 | 1.000 | 20.000 |
| nonlinear | liquid | T3 A+ & below | conformal | 0.921 | 0.014 | 0.854 | 0.971 | 20.000 |
| nonlinear | liquid | T3 A+ & below | gaussian | 0.876 | 0.022 | 0.756 | 0.962 | 20.000 |
| stress | illiquid | T1 AAA..AA+ | conformal | 0.908 | 0.015 | 0.821 | 0.960 | 20.000 |
| stress | illiquid | T1 AAA..AA+ | gaussian | 0.977 | 0.007 | 0.939 | 1.000 | 20.000 |
| stress | illiquid | T2 AA..AA- | conformal | 0.917 | 0.024 | 0.809 | 1.000 | 20.000 |
| stress | illiquid | T2 AA..AA- | gaussian | 0.884 | 0.024 | 0.771 | 0.967 | 20.000 |
| stress | illiquid | T3 A+ & below | conformal | 0.924 | 0.012 | 0.878 | 0.989 | 20.000 |
| stress | illiquid | T3 A+ & below | gaussian | 0.671 | 0.026 | 0.580 | 0.810 | 20.000 |
| stress | liquid | T1 AAA..AA+ | conformal | 0.930 | 0.012 | 0.879 | 0.978 | 20.000 |
| stress | liquid | T1 AAA..AA+ | gaussian | 0.992 | 0.003 | 0.971 | 1.000 | 20.000 |
| stress | liquid | T2 AA..AA- | conformal | 0.924 | 0.021 | 0.778 | 1.000 | 20.000 |
| stress | liquid | T2 AA..AA- | gaussian | 0.965 | 0.014 | 0.872 | 1.000 | 20.000 |
| stress | liquid | T3 A+ & below | conformal | 0.933 | 0.015 | 0.882 | 0.990 | 20.000 |
| stress | liquid | T3 A+ & below | gaussian | 0.819 | 0.021 | 0.714 | 0.909 | 20.000 |

## Scaling & latency

```json
{
  "x1": {
    "bonds": 1619,
    "trades": 20587,
    "train_rows": 9772,
    "generate_s": 0.46450620517134666,
    "total_valuation_s": 8.419701140373945,
    "panel_s": 0.42749953642487526,
    "features_train_s": 0.017880700528621674,
    "model_fit_s": 6.8915408328175545,
    "calibrate_s": 0.02460820972919464,
    "predict_s": 1.009765900671482
  },
  "micro": {
    "price_from_yield_per_s": 1351076.0954147861,
    "ytm_solves_per_s": 369630.5470917309,
    "ytm_roundtrip_max_abs_err": 5.134781488891349e-16,
    "single_quote_latency_ms": {
      "50": 8.158022537827492,
      "95": 8.509130403399467,
      "99": 9.358572810888285
    },
    "batch_quote_per_s": 31545.286505675787
  },
  "x10": {
    "bonds": 16478,
    "trades": 236305,
    "train_rows": 111023,
    "generate_s": 4.610911533236504,
    "total_valuation_s": 49.230195578187704,
    "panel_s": 4.4013001173734665,
    "features_train_s": 0.255230400711298,
    "model_fit_s": 34.174777671694756,
    "calibrate_s": 0.14934974536299706,
    "predict_s": 9.610871247947216
  }
}
```

## Environment

```json
{
  "python": "3.12.16",
  "platform": "Linux-5.15.0-1063-nvidia-x86_64-with-glibc2.35",
  "processor": "x86_64",
  "cpu_count": 30,
  "numpy": "2.5.5",
  "pandas": "3.1.2",
  "scikit_learn": "1.9.1",
  "omp_num_threads": "1"
}
```