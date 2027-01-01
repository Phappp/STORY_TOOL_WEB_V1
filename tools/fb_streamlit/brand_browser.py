"""Executed inside FBPageManager's look context."""
# ruff: noqa: F821
import json
import time


def verify_actor():
    guard()
    if not js("location.origin==='https://www.facebook.com'") or _cookie("i_user") != PARAMS["page_id"]:
        raise FBError("Sai Trang Facebook")


def button(labels, dialog=False):
    verify_actor()
    return js("""(() => {
      const scope = %s;
      if(!scope) return null;
      const matches = [...scope.querySelectorAll('button,[role=button],[role=menuitem],a')]
        .filter(e=> e.offsetWidth && e.offsetHeight && e.ariaDisabled!=='true' &&
          %s.includes((e.getAttribute('aria-label')||e.innerText||'').trim()));
      if(matches.length!==1) return null;
      const el=matches[0];
      el.scrollIntoView({block:'center'});
      const r=el.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;
      return el.contains(document.elementFromPoint(x,y))?[x,y]:null;
    })()""" % ("[...document.querySelectorAll('[role=dialog]')].filter(e=>e.offsetWidth).pop()" if dialog else "document",
                json.dumps(labels)))


def photo():
    go(PARAMS["page_url"], 5)
    verify_actor()
    if not js("""(()=>{const e=document.querySelector('[aria-label="Profile picture actions"],[aria-label="Thao tác với ảnh đại diện"]');if(!e)return false;e.click();return true})()"""):
        return "Không thấy menu ảnh đại diện."
    time.sleep(2)
    upload = ["Upload photo", "Upload Photo", "Tải ảnh lên"]
    if not button(upload):
        if not click(button(["Update profile picture", "Choose profile picture", "Select profile picture",
                             "Edit profile picture", "Cập nhật ảnh đại diện", "Chọn ảnh đại diện"]), 3):
            return "Không thấy mục cập nhật avatar."
    pos = button(upload)
    if not pos:
        return "Không thấy nút tải ảnh lên."
    attach_files(pos, [PARAMS["image"]])
    time.sleep(5)
    if not js("""(() => {const d=[...document.querySelectorAll('[role=dialog]')].filter(e=>e.offsetWidth).pop();
      return !!d && /profile picture|ảnh đại diện/i.test(d.innerText) && !!d.querySelector('canvas,img,svg image')})()"""):
        return "Không xác minh được bản xem trước."
    if not click(button(["Save", "Lưu"], True), 8):
        return "Không thấy nút lưu ảnh."
    verify_actor()
    if js("[...document.querySelectorAll('[role=dialog]')].some(e=>e.offsetWidth && /profile picture|ảnh đại diện/i.test(e.innerText))"):
        return "Hộp thoại vẫn mở. Kiểm tra Facebook."
    return "Đã gửi ảnh. Cần kiểm tra lại trên Trang."


def rename():
    go("https://www.facebook.com/settings/?tab=additional_profile_info_category", 5)
    verify_actor()
    old = PARAMS["current"]
    name = PARAMS["name"]
    if old == name:
        return "Tên đã trùng với bản quét."
    if not click(button(["Name\n" + old, "Tên\n" + old]), 6):
        return "Không khớp tên hiện tại. Quét lại Trang."
    verify_actor()
    if not js("""(()=>{const els=[...document.querySelectorAll('input[type=text]')]
      .filter(e=>e.offsetWidth && e.value===%s);
      if(els.length!==1)return false;
      els[0].focus();els[0].select();return document.activeElement===els[0]})()""" % json.dumps(old)):
        return "Không thấy ô tên hoặc Facebook giới hạn đổi tên."
    cdp("Input.insertText",text=name)
    time.sleep(1)
    if not js("document.activeElement.value===" + json.dumps(name)):
        return "Tên nhập chưa khớp."
    if not click(button(["Review change", "Xem lại thay đổi"]), 5):
        return "Không mở được bước duyệt tên."
    verify_actor()
    if js("!!document.querySelector('input[type=password]')"):
        return "Facebook yêu cầu xác thực trực tiếp."
    if not js("""(()=>{const values=[...document.querySelectorAll('input')].filter(e=>e.offsetWidth).map(e=>e.value);
        return %s.every(v=>values.includes(v)||document.body.innerText.split('\\n').includes(v))})()""" % json.dumps([old,name])):
        return "Không xác minh được tên mới ở bước duyệt."
    if not click(button(["Submit for approval", "Gửi để phê duyệt", "Gửi để xét duyệt"]), 7):
        return "Không thấy nút gửi duyệt."
    verify_actor()
    if js("!!document.querySelector('input[type=password]')"):
        return "Cần xác nhận mật khẩu trực tiếp trên Facebook trong ixBrowser."
    if js("/request (has been )?submitted|request is pending|đã gửi yêu cầu/i.test(document.body.innerText)"):
        return "Đã gửi yêu cầu đổi tên. Chờ Facebook duyệt."
    return "Chưa xác minh được yêu cầu. Kiểm tra Facebook trước khi thử lại."


if PARAMS["field"] == "avatar":
    OUT = {"status": photo()}
else:
    # The manager closes its work tab. Preserve only the native confirmation tab.
    _, anchor = context_of(PARAMS["fb_uid"])
    tab = open_tab(anchor, "about:blank")
    keep = False
    try:
        status = rename()
        keep = status.startswith("Cần xác nhận") or status.startswith("Facebook yêu cầu")
        OUT = {"status": status, "keep": keep}
    finally:
        if not keep:
            close_tab(tab)
