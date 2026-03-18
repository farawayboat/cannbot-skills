# Ascend C 红线编码准则

## 文档说明

本文档整合 C++ 安全编码规范核心条款，为 Ascend C 代码检视提供红线编码准则指导。

**适用范围**：Ascend C 算子开发、CANN 相关 C++ 代码开发

**使用方法**：
- 代码检视时，对照本准则逐条检查
- 每个条款包含描述、错误示例、正确示例
- 关注标注的 CWE 编号以了解相关安全漏洞类型

## 快速索引

| 规范编号 | 规范名称 | 类别 | CWE 编号 |
|---------|---------|------|---------|
| 2.1 | 确保有符号整数运算不溢出 | 数值运算 | - |
| 2.2 | 确保无符号整数运算不回绕 | 数值运算 | CWE-190 |
| 2.3 | 确保除法和余数运算不会导致除以零错误 | 数值运算 | - |
| 2.4 | 禁止使用未初始化的变量 | 内存与指针 | - |
| 2.5 | 指向资源句柄或描述符的变量，在资源释放后立即赋予新值 | 内存与指针 | - |
| 2.6 | 外部数据作为数组索引时必须确保在数组大小范围内 | 内存与指针 | CWE-119, CWE-123, CWE-125 |
| 2.7 | 禁止通过对指针变量进行sizeof操作来获取数组大小 | 内存与指针 | - |
| 2.8 | 指针操作，使用前必须要判空 | 内存与指针 | CWE-170, CWE-464 |
| 2.9 | 资源申请后必须判断是否成功 | 资源管理 | - |
| 2.10 | 外部输入作为内存操作相关函数的复制长度时，需要校验其合法性 | 输入验证 | - |
| 2.11 | 外部输入数据需要做合法性校验 | 输入验证 | - |
| 2.12 | 资源泄露（内存、句柄、锁等） | 资源管理 | - |
| 2.13 | 访问临界资源需要进行保护 | 并发安全 | - |

---

## 详细规范

### 一、数值运算安全

数值运算安全涉及整数溢出、回绕、除零错误等关键安全问题。

#### 2.1 确保有符号整数运算不溢出

**【描述】**
有符号整数溢出是未定义的行为。出于安全考虑，对外部数据中的有符号整数值在如下场景中使用时，需要确保运算不会导致溢出：

- 指针运算的整数操作数(指针偏移值)
- 数组索引
- 变长数组的长度(及长度运算表达式)
- 内存拷贝的长度
- 内存分配函数的参数
- 循环判断条件

在精度低于int的整数类型上进行运算时，需要考虑整数提升。程序员还需要掌握整数转换规则，包括隐式转换规则，以便设计安全的算术运算。

##### 1) 加法

**【错误代码示例】**(加法)

如下代码示例中，参与加法运算的整数是外部数据，在使用前未做校验，可能出现整数溢出。

```cpp
int num_a = ... // 来自外部数据
int num_b = ... // 来自外部数据
int sum = num_a + num_b;
...
```

**【正确代码示例】**(加法)

```cpp
int num_a = ... // 来自外部数据
int num_b = ... // 来自外部数据
int sum = 0;
if (((num_a > 0) && (num_b > (INT_MAX - num_a))) ||
	((num_a < 0) && (num_b < (INT_MIN - num_a)))) {
  	... // 错误处理
}
sum = num_a + num_b;
...
```

##### 2) 减法

**【错误代码示例】**(减法)

如下代码示例中，参与减法运算的整数是外部数据，在使用前未做校验，可能出现整数溢出，进而造成后续的内存复制操作出现缓冲区溢出。

```cpp
unsigned char  *content = ... // 指向报文头的指针
size_t content_size = ... // 缓冲区的总长度
int total_len = ... // 报文总长度
int skip_len = ... // 从消息中解析出来的需要忽略的数据长度
// 用total_len - skip_len 计算剩余数据长度，可能出现整数溢出
(void)memmove(content, content + skip_len, total_len - skip_len);
...
```

**【正确代码示例】**(减法)

如下代码示例中，重构为使用size_t类型的变量表示数据长度，并校验外部数据长度是否在合法范围内。

```cpp
unsigned char *content = ... //指向报文头的指针
size_t content_size = ... // 缓冲区的总长度
size_t total_len = ... // 报文总长度
size_t skip_len = ... // 从消息中解析出来的需要忽略的数据长度
if (skip_len >= total_len || total_len > content_size) {
	... // 错误处理
}

(void)memmove(content, content + skip_len, total_len - skip_len);
...
```

##### 3) 乘法

**【错误代码示例】**(乘法)

如下代码示例中，内核代码对来自用户态的数值范围做了校验，但是由于opt是int类型，而校验条件中错误的使用了ULONG_MAX进行限制，导致整数溢出。

```cpp
int opt = ... // 来自用户态
if ((opt < 0) || (opt > (ULONG_MAX / (60 * HZ)))) { // 错误的使用了ULONG_MAX做上限校验
	return -EINVAL;
}

... = opt * 60 * HZ; // 可能出现整数溢出
...
```

**【正确代码示例】**(乘法)

一种改进方案是将opt的类型修改为unsigned long类型，这种方案适用于修改了变量类型更符合业务逻辑的场景。

```cpp
unsigned long opt = ... // 将类型重构为 unsigned long 类型。
if (opt > (ULONG_MAX / (60 * HZ))) {
	return -EINVAL;
}
... = opt * 60 * HZ;
...
```

另一种改进方案是将数值上限修改为INT_MAX。

```cpp
int opt = ... // 来自用户态
if ((opt < 0) || (opt > (INT_MAX / (60 * HZ)))) { // 修改使用INT_MAX作为上限值
	return -EINVAL;
}
... = opt * 60 * HZ;
```

##### 4) 除法

**【错误代码示例】**(除法)

如下代码示例中，做除法运算前只检查了是否出现被零除的问题，缺少对数值范围的校验，可能出现整数溢出。

```cpp
int num_a =  ... // 来自外部数据
int num_b =  ... // 来自外部数据
int result = 0;

if (num_b == 0) {
	... // 对除数为0的错误处理
}

result = num_a / num_b; // 可能出现整数溢出
...
```

**【正确代码示例】**(除法)

如下代码示例中，按照最大允许值进行校验，防止整数溢出，在编程时可根据具体业务场景做更严格的值域校验。

```cpp
int num_a = ... // 来自外部数据

int num_b = ... // 来自外部数据

int result = 0;

// 检查除数为0及除法溢出错误

if ((num_b == 0) || ((num_a == INT_MIN) && (num_b == -1))) {

  ... // 错误处理

}

result = num_a / num_b;
...
```

##### 5) 求余数

**【错误代码示例】**(求余数)

```cpp
int num_a = ... // 来自外部数据
int num_b = ... // 来自外部数据
int result = 0;
if (num_b == 0) {
	... // 对除数为0的错误处理
}

result = num_a % num_b; // 可能出现整数溢出
...
}
```

**【正确代码示例】**(求余数)

如下代码示例中，按照最大允许值进行校验，防止整数溢出。在编程时可根据具体业务场景做更严格的值域校验。

```cpp
int num_a =  ... // 来自外部数据
int num_b =  ... // 来自外部数据
int result = 0;

// 检查除数为0及除法溢出错误
if ((num_b == 0)  || ((num_a == INT_MIN) && (num_b == -1))) {
	... // 错误处理
}

result = num_a % num_b;
...
}
```

##### 6) 一元减

当操作数等于有符号整数类型的最小值时，在二进制补码一元求反期间会发生溢出。

**【错误代码示例】**(一元减)

如下代码示例中，计算前未校验数值范围，可能出现整数溢出。

```cpp
int num_a = ... // 来自外部数据
int result = -num_a; // 可能出现整数溢出
...
```

**【正确代码示例】**(一元减)

如下代码示例中，按照最大允许值进行校验，防止整数溢出。在编程时可根据具体业务场景做更严格的值域校验。

```cpp
int num_a =  ... // 来自外部数据
int result = 0;

if (num_a == INT_MIN) {
	... // 错误处理
}

result = -num_a;
...
```

#### 2.2 确保无符号整数运算不回绕

**【描述】**

涉及无符号操作数的计算永远不会溢出，因为超出无符号整数类型表示范围的计算结果会按照（结果类型可表示的最大值 + 1）的数值取模。

这种行为更多时候被非正式地称为无符号整数回绕。

在精度低于int的整数类型上进行运算时，需要考虑整数提升。程序员还需要掌握整数转换规则，包括隐式转换规则，以便设计安全的算术运算。

出于安全考虑，对外部数据中的无符号整数值在如下场景中使用时，需要确保运算不会导致回绕：

- 指针运算的整数操作数(指针偏移值)
- 数组索引
- 变长数组的长度(及长度运算表达式)
- 内存拷贝的长度
- 内存分配函数的参数
- 循环判断条件

##### 1) 加法

**【错误代码示例】**(加法)

如下代码示例中，校验下一个子报文的长度加上已处理报文的长度是否超过了整体报文的最大长度，在校验条件中的加法运算可能会出现整数回绕，造成绕过该校验的问题。

```cpp
size_t total_len =  ... // 报文的总长度
size_t read_len = 0 // 记录已经处理报文的长度
...
size_t pkt_len = parse_pkt_len(); // 从网络报文中解析出来的下一个子报文的长度
if (read_len + pkt_len > total_len) { // 可能出现整数回绕
	... // 错误处理
}

...
read_len += pkt_len;
...
```

**【正确代码示例】**(加法)

由于read_len变量记录的是已经处理报文的长度，必然会小于total_len，因此将代码中的加法运算修改为减法运算，导致条件绕过。

```cpp
size_t total_len = ... // 报文的总长度
size_t read_len = 0; // 记录已经处理报文的长度
...

size_t pkt_len = parse_pkt_len(); // 来自网络报文
if (pkt_len > total_len - read_len) {
	... // 错误处理
}

...
read_len += pkt_len;
...
```

##### 2) 减法

**【错误代码示例】**(减法)

如下代码示例中，校验len合法范围的运算可能会出现整数回绕，导致条件绕过。

```cpp
size_t len = ... // 来自用户态输入
if (SCTP_SIZE_MAX - len < sizeof(SctpAuthBytes)) { // 减法操作可能出现整数回绕
	... // 错误处理
}

... = kmalloc(sizeof(SctpAuthBytes) + len, gfp); // 可能出现整数回绕
...
```

**【正确代码示例】**(减法)

如下代码示例中，调整减法运算的位置（需要确保编译期间减法表达式的值不翻转），避免整数回绕问题。

```cpp
size_t len = ... // 来自用户态输入
if (len > SCTP_SIZE_MAX - sizeof(SctpAuthBytes)) { // 确保编译期间减法表达式的值不翻转
	... // 错误处理
}

... = kmalloc(sizeof(SctpAuthBytes) + len, gfp);
...
```

##### 3) 乘法

**【错误代码示例】**（乘法）

如下代码示例中，使用外部数据计算申请内存长度时未校验，可能出现整数回绕。

```cpp
size_t width =  ... // 来自外部数据
size_t hight =  ... // 来自外部数据
unsigned unsigned char  *buf = (unsigned char  *)malloc(width  * hight);
```

无符号整数回绕可能导致分配的内存不足。

**【正确代码示例】**（乘法）

如下代码是一种解决方案，校验参与乘法运算的整数数值范围，确保不会出现整数回绕。

```cpp
size_t width =  ... // 来自外部数据
size_t hight =  ... // 来自外部数据
if (width == 0 || hight == 0) {
	... // 错误处理
}

if (width  > SIZE_MAX / hight) {
	... // 错误处理
}

unsigned char  *buf = (unsigned char  *)malloc(width  * hight);
```

**【例外】**
为正确执行程序，必要时无符号整数可能表现出模态（回绕）。建议将变量声明明确注释为支持模数行为，并且对该整数的每个操作也应明确注释为支持模数行为。

**【相关软件CWE编号】** CWE-190

#### 2.3 确保除法和余数运算不会导致除以零的错误(被零除)

**【描述】**

整数的除法和取余运算的第二个操作数值为0会导致程序产生未定义的行为，因此使用时要确保整数的除法和余数运算不会导致除零错误(被零除，下同)。

##### 1) 除法

**【错误代码示例】**(除法)

有符号整数类型的除法运算如果限制不当，会导致溢出。

如下示例对有符号整数进行的除法运算做了防止溢出限制，确保不会导致溢出，但不能防止有符号操作数num_a和num_b之间的除法过程中出现除零错误：

```cpp
int num_a_a =  ... // 来自外部数据
int num_b_b =  ... // 来自外部数据
int result = 0;

if ((num_a_a == INT_MIN) && (num_b_b == -1)) {
	... // 错误处理
}

result = num_a_a / num_b_b; // 可能出现除零错误
...
```

**【正确代码示例】**(除法)

如下代码示例中，添加num_b_b是否为0的校验，防止除零错误。

```cpp
int num_a_a =  ... // 来自外部数据
int num_b_b =  ... // 来自外部数据
int result = 0;

if ((num_b_b == 0)  || ((num_a_a == INT_MIN) && (num_b_b == -1))) {
	... // 错误处理
}

result = num_a_a / num_b_b;
...
```

##### 2) 取余

**【错误代码示例】**(求余数)

如下代码，同除法的错误代码示例一样，可能出现除零错误，因为许多平台以相同的指令实现求余数和除法运算。

```cpp
int num_a_a =  ... // 来自外部数据
int num_b_b =  ... // 来自外部数据
int result = 0;

if ((num_a_a == INT_MIN) && (num_b_b == -1)) {
	... // 错误处理
}

result = num_a_a % num_b_b; // 可能出现除零错误
...
```

**【正确代码示例】**(求余数)

如下代码示例中，添加num_b_b是否为0的校验，防止除零错误。

```cpp
int num_a_a =  ... // 来自外部数据
int num_b_b =  ... // 来自外部数据
int result = 0;

if ((num_b_b == 0)  || ((num_a_a == INT_MIN) && (num_b_b == -1))) {
	... // 错误处理
}

result = num_a_a % num_b_b;
...
```

---

### 二、内存与指针安全

内存与指针安全涉及未初始化变量、悬空指针、数组越界、空指针解引用等关键安全问题。

#### 2.4 禁止使用未初始化的变量

**【描述】**
这里的变量，指的是局部动态变量，并且还包括内存堆上申请的内存块。 因为他们的初始值都是不可预料的，所以禁止未经有效初始化就直接读取其值。

```cpp
void foo( ...)
{
	int data;
	bar(data); // 错误：未初始化就使用
	...
}
```

如果有不同分支，要确保所有分支都得到初始化后才能使用：

```cpp
#define CUSTOMIZED_SIZE 100
void foo( ...)
{
	int data;
	if (condition > 0) {
		data = CUSTOMIZED_SIZE;
	}

	bar(data); // 错误：部分分支该值未初始化
	...
}
```

#### 2.5 指向资源句柄或描述符的变量，在资源释放后立即赋予新值

**【描述】**
指向资源句柄或描述符的变量包括指针、文件描述符、socket描述符以及其它指向资源的变量。
以指针为例，当指针成功申请了一段内存之后，在这段内存释放以后，如果其指针未立即设置为NULL，也未分配一个新的对象，那这个指针就是一个悬空指针。
如果再对悬空指针操作，可能会发生重复释放或访问已释放内存的问题，造成安全漏洞。
消减该漏洞的有效方法是将释放后的指针立即设置为一个确定的新值，例如设置为NULL。对于全局性的资源句柄或描述符，在资源释放后，应该马上设置新值，以避免使用其已释放的无效值；对于只在单个函数内使用的资源句柄或描述符，应确保资源释放后其无效值不被再次使用。

**【错误代码示例】**
如下代码示例中，根据消息类型处理消息，处理完后释放掉body或head指向的内存，但是释放后未将指针设置为NULL。如果还有其他函数再次处理该消息结构体时，可能出现重复释放内存或访问已释放内存的问题。

```cpp
int foo(void)
{
	SomeStruct *msg = NULL;
	... // 初始化msg->type，分配 msg->body 的内存空间
	if (msg->type == MESSAGE_A) {
		...
		free(msg->body);
	}

	...
EXIT:
	...
	free(msg->body);
	return ret;
}
```

**【正确代码示例】**
如下代码示例中，立即对释放后的指针设置为NULL，避免重复放指针。

```cpp
int foo(void)
{
	SomeStruct  *msg = NULL;
	... // 初始化msg->type，分配 msg->body 的内存空间

	if (msg->type == MESSAGE_A) {
		...
		free(msg->body);
		msg->body = NULL;
	}

	...
EXIT:
	...
	free(msg->body);
	return ret;
}
```

当free()函数的入参为NULL时，函数不执行任何操作。

**【错误代码示例】**
如下代码示例中文件描述符关闭后未赋新值。

```cpp
SOCKET s = INVALID_SOCKET;
int fd = -1;
...
closesocket(s);
...
close(fd);
...
```

**【正确代码示例】**
如下代码示例中，在资源释放后，对应的变量应该立即赋予新值。

```cpp
SOCKET s = INVALID_SOCKET;
int fd = -1;
...
closesocket(s);
s = INVALID_SOCKET;
...
close(fd);
fd = -1;
...
```

#### 2.6 外部数据作为数组索引时必须确保在数组大小范围内

**【描述】**
外部数据作为数组索引对内存进行访问时，必须对数据的大小进行严格的校验，确保数组数组索引在有效范围内，否则会导致严重的错误。
当一个指针指向数组元素时，可以指向数组最后一个元素的下一个元素的位置，但是不能读写该位置的内存。

**【错误代码示例】**
如下代码示例中, set_dev_id()函数存在差一错误，当 index 等于 DEV_NUM 时，恰好越界写一个元素；
同样get_dev()函数也存在差一错误，虽然函数执行过程中没有问题，但是当解引用这个函数返回的指针时，行为是未定义的。

```cpp
#define DEV_NUM 10
#define MAX_NAME_LEN 128
typedef struct {
	int id;
	char name[MAX_NAME_LEN];
} Dev;

static Dev devs[DEV_NUM];
int set_dev_id(size_t index, int id)
{
	if (index > DEV_NUM) { // 错误：差一错误。
 		... // 错误处理
	}

	devs[index].id = id;
	return 0;
}

static Dev *get_dev(size_t index)
{
	if (index > DEV_NUM) { // 错误：差一错误。
 		... // 错误处理
	}

	return devs + index;
}
```

**【正确代码示例】**
如下代码示例中，修改校验索引的条件，避免差一错误。

```cpp
#define DEV_NUM 10
#define MAX_NAME_LEN 128
typedef struct {
	int id;
	char name[MAX_NAME_LEN];
} Dev;

static Dev devs[DEV_NUM];

int set_dev_Id (size_t index, int id)
{
	if (index >= DEV_NUM) {
		... // 错误处理
	}

	devs[index].id = id;
	return 0;
}

static Dev *get_dev(size_t index)
{
	if (index >= DEV_NUM) {
 		... // 错误处理
	}

	return devs + index;
}
```

**【相关软件CWE编号】** CWE-119，CWE-123，CWE-125

#### 2.7 禁止通过对指针变量进行sizeof操作来获取数组大小

**【描述】**
将指针当做数组进行sizeof操作时，会导致实际的执行结果与预期不符。例如：变量定义 char *p = array，其中array的定义为char array[LEN]，表达式sizeof(p) 得到的结果与 sizeof(char *)相同，并非array的长度。

**【错误代码示例】**
如下代码示例中，buffer和path分别是指针和数组，程序员想对这2个内存进行清0操作，但由于程序员的疏忽，将内存大小了误写成了sizeof(buffer)，与预期不符。

```cpp
char path[MAX_PATH];
char *buffer = (char *)malloc(SIZE);
...
(void)memset(path, 0, sizeof(path));
// sizeof与预期不符，其结果为指针本身的大小而不是缓冲区大小
(void)memset(buffer, 0, sizeof(buffer));
```

**【正确代码示例】**
如下代码示例中，将sizeof(buffer)修改为申请的缓冲区大小：

```cpp
char path[MAX_PATH];
char *buffer = (char *)malloc(SIZE);
...
(void)memset(path, 0, sizeof(path));
(void)memset(buffer, 0, SIZE); // 使用申请的缓冲区大小
```

#### 2.8 指针操作，使用前必须要判空

**【描述】**解引用空指针会导致程序产生未定义行为，通常会造成程序异常终止。

* 指针变量在使用前，一定要做好初始化的赋值，严禁对空指针进行访问；
* 对于指针所代表的地址空间的任何操作，一定要保证空间的有效性；
* 指针指向的内存释放后，操作系统并不会自动将指针置为NULL，需要调用者将指针显式置为NULL，防止"野指针"
* 内部函数传参时，在上级调用函数能确保传参不会为NULL的情况下，可以不对入参进行非NULL检查。

**【错误代码示例】**

```cpp
// result 未做除空指针判断
auto result = executor->AllocTensor(self->GetDataType(), op::Format::FORMAT_ND, op::Format::FORMAT_ND);
INFER_SHAPE(BinaryCrossEntropy, OP_INPUT(self, target, weight), OP_OUTPUT(result), OP_ATTR(reduction));
```

**【正确代码示例】**

```cpp
// 业务中较多场景会需要申请指针，可以在申请加校验，保证业务场景不会触发空指针的解引用
auto result = executor->AllocTensor(self->GetDataType(), op::Format::FORMAT_ND, op::Format::FORMAT_ND);
CHECK_RET(reluOut != nullptr, nullptr);
INFER_SHAPE(BinaryCrossEntropy, OP_INPUT(self, target, weight), OP_OUTPUT(result), OP_ATTR(reduction));
```

**【错误代码示例】**

```cpp
// 未对context.GetOptionalInputDesc(ATTEN_MASK_INPUT_INDEX)进行非空判断，导致coredump
uint32_t attenMaskTypeSize = NUM_BYTES_BOOL; // default DT_BOOL
auto attenMaskInput = context.GetOptionalInputTensor(ATTEN_MASK_INPUT_INDEX);
if (attenMaskInput != nullptr) {
   auto attenMaskDataType = context.GetOptionalInputDesc(ATTEN_MASK_INPUT_INDEX)->GetDataType();
   ......
}
```

**【正确代码示例】**

```cpp
uint32_t attenMaskTypeSize = NUM_BYTES_BOOL; // default DT_BOOL
auto attenMaskInput = context.GetOptionalInputTensor(ATTEN_MASK_INPUT_INDEX);
if (attenMaskInput != nullptr) {
    OP_TILING_CHECK(context.GetOptionalInputDesc(ATTEN_MASK_INPUT_INDEX) == nullptr,
                VECTOR_INNER_ERR_REPORT_TILIING(context.GetNodeName(), "Desc of tensor atten_mask is nullptr"),
                return ge::GRAPH_FAILED);  // 校验空指针，报错退出

    auto attenMaskDataType = context.GetOptionalInputDesc(ATTEN_MASK_INPUT_INDEX)->GetDataType();
    ......}
```

**【相关软件CWE编号】** CWE-170，CWE-464

---

### 三、资源管理

资源管理涉及资源申请失败检查、内存/句柄/锁泄漏等关键安全问题。

#### 2.9 资源申请后必须判断是否成功

**【描述】**
内存、对象、stream、notify等资源申请分配一旦失败，那么后续的操作会存在未定义的行为风险。比如malloc申请失败返回了空指针，对空指针的解引用是一种未定义行为，需要进行异常捕获或返回值校验。

**【错误代码示例】**
如下代码示例中，调用malloc分配内存之后，没有判断是否成功，直接引用了p。如果malloc失败，它将返回一个空指针并传递给p。当如下代码在内存拷贝中解引用了该空指针p时，程序会出现未定义行为。

```cpp
struct tm *make_tm(int year, int mon, int day, int hour, int min, int sec)
{
	struct tm *tmb = (struct tm*)malloc(sizeof(*tmb));
	tmb->year = year;
	...

	return tmb;
}
```

**【正确代码示例】**
如下代码示例中，在malloc分配内存之后，立即判断其是否成功，消除了上述的风险。

```cpp
struct tm  *make_tm(int(int year, int mon, int day, int hour, int min, int sec)
{
	struct tm  *tmb = (struct tm *)malloc(sizeof(*tmb));
	if (tmb == NULL) {
		... // 错误处理
	}

	tmb->year = year;
	...
	return tmb;
}
```

#### 2.12 资源泄露（内存、句柄、锁等）

**【描述】**

* 1、资源申请和释放必须匹配，包括：内存类的malloc/free/alloc_page/free_page, 锁的lock/unlock、文件的open/close，文件引用的fget/fput，symbol的symbol_get/symbol_put，内存的mm_get/mm_put，尤其关注异常分支和异常场景。
* 2、释放结构体/类/数组/各类数据容器指针前，必须先释放成员指针
* 3、对外接口处理涉及资源申请但未释放，引起资源泄露，导致拒绝服务
* 4、C++捕获异常时确保恢复程序的一致性; 建议使用RAII模式，确保资源在异常发生时自动释放

---

### 四、输入验证

输入验证涉及外部输入合法性校验、缓冲区溢出防护等关键安全问题。

#### 2.10 外部输入作为内存操作相关函数的复制长度时，需要校验其合法性

**【描述】**
将数据复制到容量不足以容纳该数据的内存中会导致缓冲区溢出。为了防止此类错误，必须根据目标容量的大小限制被复制的数据大小，或者必须确保目标容量大小以容纳要复制的数据。

**【错误代码示例】**
外部输入的数据不一定会直接作为内存复制长度使用，还可能会间接参与内存复制操作。
如下代码示例中，inputTable->count来自外部报文，虽然没有直接作为内存复制长度使用，而是作为for循环体的上限使用，间接参与了内存复制操作。由于没有校验其大小，可造成缓冲区溢出：

```cpp
typedef struct {
	size_t count;
	int val[MAX_num_bERS];
} ValueTable;

ValueTable *value_table_dup(const ValueTable *input_table)
{
	ValueTable *output_table = ... // 分配内存
	...
	for (size_t i = 0; i  < input_table->count; i++) {
		output_table->val[i] = input_table->val[i];
	}
  	...
}
```

**【正确代码示例】**
如下代码示例中，对input_table->count做了校验。

```cpp
typedef struct {
size_t count;
int val[MAX_num_bERS];
}ValueTable;

ValueTable *value_table_dup(const ValueTable *input_table)
{
	ValueTable *output_table = ... // 分配内存
	...

	/ *
	- 根据应用场景，对来自外部报文的循环长度input_table->count
	- 与output_table->val数组大小做校验，避免造成缓冲区溢出
	*/
	if (input_table->count  > sizeof(output_table->val) / sizeof(output_table->val[0]){
		return NULL;
	}

	for (size_t i = 0; i  < input_table->count; i++) {
		output_table->val[i] = input_table->val[i];
	}

	...
}
```

#### 2.11 外部输入数据需要做合法性校验

**【描述】**

* 1、外部输入数据需要做合法性校验且确保校验范围正确
* 2、边界接口需要对传入的地址做合法性校验避免任意地址读写
* 3、需要对入参进行合法性校验避免数组越界
* 4、需要对地址偏移校验避免任意地址读写
* 5、外部传入指针需要判空后使用（模块内调用确认不会传入空指针下不需要判空）
* 6、外部入参参与循环、递归条件的运算，必须严格校验边界和终止条件
* 7、文件路径来自外部数据时，必须对其做合法性校验

---

### 五、并发安全

并发安全涉及临界资源保护、多线程数据一致性等关键安全问题。

#### 2.13 访问临界资源需要进行保护

**【描述】**临界资源的保护是多线程编程中的关键问题，不合理的访问会导致数据不一致、内存踩踏、程序崩溃、死锁等问题，需要使用互斥锁进行保护或使用线程安全函数。以下场景需要尤其注意：

* 1、多线程共享的全局变量
* 2、线程与中断都会访问的数据结构
* 3、C语言非线程安全的函数在多线程环境下调用
* 4、用户态线程与信号处理函数都会访问的变量/数据结构

---

## CWE 编号索引

| CWE 编号 | 描述 | 对应规范 |
|---------|------|---------|
| CWE-119 | 缓冲区边界内操作不当 | 2.6 |
| CWE-123 | 基于写操作的缓冲区溢出 | 2.6 |
| CWE-125 | 基于读操作的缓冲区溢出 | 2.6 |
| CWE-170 | 未正确处理空指针 | 2.8 |
| CWE-190 | 整数溢出或回绕 | 2.2 |
| CWE-464 | 意外地添加或丢失指针解引用 | 2.8 |

---

## 使用指南

### 如何使用本准则进行代码检视

1. **确定检视范围**：根据代码类型和业务场景，确定需要检视的规范类别
2. **逐条对照检查**：按照规范编号顺序，逐条检查代码是否符合要求
3. **关注错误模式**：重点关注错误代码示例中的典型错误模式
4. **参考正确实现**：参考正确代码示例中的安全实现方式
5. **记录检视结果**：将发现的问题记录到检视报告中，包含规范编号和问题描述

### Ascend C 特定注意事项

在 Ascend C 算子开发中，需特别关注：
- 数值运算溢出：多核切分、UB切分相关计算
- 内存与指针安全：GM/UB内存操作、Tiling参数校验
- 资源管理：Stream、Event、Notify等资源申请与释放
- 输入验证：Tiling参数、算子输入参数合法性校验
