def audit(root):
    return {"n": len(os.listdir(root))}


def check_param_only(root):
    for x in root:
        pass


def check_alias_deleg(root):
    w = _mod("sam")
    return w.audit(root)
