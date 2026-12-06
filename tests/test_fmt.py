from supply_qbr import fmt


def test_ratio_and_negative_zero():
    assert fmt.ratio(1.3466666) == "1.35"
    assert fmt.signed(-2.22e-16, 2) == "0.00"  # float noise must not show "-0.00"


def test_signed_and_percent():
    assert fmt.signed(0.42, 2) == "+0.42"
    assert fmt.signed(-0.0733, 2) == "-0.07"
    assert fmt.pct(1.2071) == "+1.2%"
    assert fmt.pct(-26.43) == "-26.4%"


def test_dollars_in_billions():
    # 668,817.67 million dollars = 668.8 billion
    assert fmt.usd_bn(668817.6667) == "$668.8bn"


def test_index_one_place():
    assert fmt.index(135.3333) == "135.3"
