import Foundation

@main
enum ViewerCountTests {
    static func main() {
        let bvid = "BV1oH4y1c7Kk"
        precondition(ViewerCountVideo(bvid: bvid, cid: 1) != nil)
        precondition(ViewerCountVideo(bvid: bvid, cid: 1) != ViewerCountVideo(bvid: bvid, cid: 2))
        for candidate in ["", "av1056417986", "BV1oH4y1c7K/", bvid + "0"] {
            precondition(ViewerCountVideo(bvid: candidate, cid: 1) == nil)
        }
        precondition(ViewerCountVideo(bvid: bvid, cid: 0) == nil)
        precondition(ViewerCountVideo(bvid: bvid, cid: -1) == nil)

        func check(_ json: String, _ expected: String?) {
            precondition(ViewerCountAPI.displayTotal(from: Data(json.utf8)) == expected, json)
        }
        func visible(_ jsonValue: String) -> String {
            #"{"code":0,"data":{"total":\#(jsonValue),"count":"4","show_switch":{"total":true}}}"#
        }
        check(visible(#""7""#), "7")
        check(visible(#"" 4000+ ""#), "4000+")
        check(visible(#""1.2万+""#), "1.2万+")
        check(visible(#""<10""#), "<10")
        check(visible("0"), "0")
        check(visible("12"), "12")
        for placeholder in ["\"\"", #""-""#, #""—""#, #""未显示""#, "-1", "false", "null"] {
            check(visible(placeholder), nil)
        }
        check(#"{"code":0,"data":{"total":"23","show_switch":{"total":false,"count":true}}}"#, nil)
        check(#"{"code":0,"data":{"total":"23"}}"#, nil)
        check(#"{"code":0,"data":{"count":"4","show_switch":{"total":true}}}"#, nil)
        check(#"{"code":-400,"data":{"total":"23","show_switch":{"total":true}}}"#, nil)
        check("invalid JSON", nil)
        print("Viewer count identifier and response tests passed")
    }
}
