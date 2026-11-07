// Package money formats rupee amounts the way the demo audience reads them (lakh grouping).
package money

import "strconv"

// INR formats 400000 as "₹4,00,000".
func INR(n int) string {
	sign := ""
	if n < 0 {
		sign, n = "-", -n
	}
	s := strconv.Itoa(n)
	if len(s) <= 3 {
		return sign + "₹" + s
	}
	head, tail := s[:len(s)-3], s[len(s)-3:]
	var groups []string
	for len(head) > 2 {
		groups = append([]string{head[len(head)-2:]}, groups...)
		head = head[:len(head)-2]
	}
	if head != "" {
		groups = append([]string{head}, groups...)
	}
	out := ""
	for _, g := range groups {
		out += g + ","
	}
	return sign + "₹" + out + tail
}
